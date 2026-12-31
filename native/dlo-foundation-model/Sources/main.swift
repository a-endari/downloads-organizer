import Foundation
import FoundationModels

@main
struct DLOFoundationModel {
    static func main() async {
        let model = SystemLanguageModel.default

        if CommandLine.arguments.contains("--availability") {
            printAvailability(model)
            return
        }

        if CommandLine.arguments.contains("--request") {
            await handleRequest(model)
            return
        }

        print("macOS Foundation Models check")
        printAvailability(model)

        guard model.isAvailable else {
            return
        }

        let session = LanguageModelSession(instructions: """
            You classify downloaded files. Reply briefly and only with a useful suggestion.
            Do not claim to have moved or renamed anything.
            """)

        do {
            let response = try await session.respond(to: """
                Classify this downloaded file and suggest a clean filename.
                Filename: Introduction_to_Machine_Learning_2025.pdf
                Allowed categories: document, ebook, code, picture, audio, video, archive, other
                Return: category, proposed filename, and one short reason.
                """)
            print("test response:")
            print(response.content)
            print("offline: Foundation Models is being used through the on-device model")
        } catch {
            print("model test failed: \(error)")
            exit(1)
        }
    }

    private static func handleRequest(_ model: SystemLanguageModel) async {
        guard model.isAvailable else {
            print("{\"error\":\"model unavailable\"}")
            exit(2)
        }

        guard let line = readLine(), let request = try? JSONSerialization.jsonObject(
            with: Data(line.utf8)
        ) as? [String: Any],
        let filename = request["filename"] as? String,
        let categories = request["categories"] as? [String] else {
            print("{\"error\":\"invalid request\"}")
            exit(3)
        }

        let categoryList = categories.joined(separator: ", ")
        let context = (request["context"] as? [String: Any]) ?? [:]
        let contextJSON = (try? JSONSerialization.data(withJSONObject: context))
            .flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
        let session = LanguageModelSession(instructions: """
            You suggest safe filenames and categories for downloaded files.
            Return exactly one compact JSON object with these string/number fields:
            category, proposed_name, confidence, reason.
            category must be one of the allowed categories. Keep the extension.
            Use the supplied metadata only as supporting evidence. Never invent facts.
            Never include markdown or extra text.
            """)

        do {
            let response = try await session.respond(to: """
                Filename: \(filename)
                Allowed categories: \(categoryList)
                Available metadata (JSON): \(contextJSON)
                Return a cleaned filename and the best category.
                """)
            print(response.content)
        } catch {
            print("{\"error\":\"model request failed\"}")
            exit(4)
        }
    }

    private static func printAvailability(_ model: SystemLanguageModel) {
        switch model.availability {
        case .available:
            print("available")
        case .unavailable(let reason):
            print("unavailable:\(reasonText(reason))")
        }
    }

    private static func reasonText(
        _ reason: SystemLanguageModel.Availability.UnavailableReason
    ) -> String {
        switch reason {
        case .deviceNotEligible:
            return "device not eligible"
        case .appleIntelligenceNotEnabled:
            return "Apple Intelligence is not enabled"
        case .modelNotReady:
            return "model is not ready yet"
        @unknown default:
            return "unknown availability reason"
        }
    }
}
