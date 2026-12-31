// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "dlo-foundation-model",
    platforms: [.macOS(.v26)],
    targets: [
        .executableTarget(name: "dlo-foundation-model")
    ]
)
