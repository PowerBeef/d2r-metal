/// Choose between keeping the installed game, selecting its replacement data and resuming an update.
public struct UpgradePlan: Sendable {
    public let offerUpdate: Bool
    public let needsFiles: Bool
    public var playIsDefault: Bool { !offerUpdate || needsFiles }

    public init(available: Bool, build: Int?, revertedFrom: Int?, hasTarget: Bool, damaged: Bool) {
        offerUpdate = available && (build ?? 0) > (revertedFrom ?? -1)
        // An interrupted install may have already imported the exact target, even on an older app.
        needsFiles = available && (!hasTarget || damaged)
    }

    public static func spaceHint(hasTarget: Bool, selectedFolder: Bool) -> String {
        if hasTarget { return LauncherText.dmLauncherSpace }
        if selectedFolder { return LauncherText.dmLauncherCopy }
        return LauncherText.dmLauncherPackages
    }
}
