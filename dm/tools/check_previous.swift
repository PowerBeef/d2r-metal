// Check the previous feed with the same public keys and manifest rules as the launcher, including during key rotation.
import Foundation

@main
struct CheckPrevious {
    static func main() throws {
        guard CommandLine.arguments.count == 2 else { exit(2) }
        let file = URL(fileURLWithPath: CommandLine.arguments[1])
        let data = try Data(contentsOf: file)
        let signature = try Data(contentsOf: file.appendingPathExtension("sig"))
        guard ManifestSignature.isValid(signature, for: data) else { exit(1) }
        try JSONDecoder().decode(Manifest.self, from: data).validate()
    }
}
