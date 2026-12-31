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
