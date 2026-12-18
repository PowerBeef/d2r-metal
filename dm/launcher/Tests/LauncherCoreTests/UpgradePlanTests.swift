/// Check that an upgrade never requires giving up Play to choose new game data.
import Testing
@testable import LauncherCore

@Test func upgradeChoices() {
    for available in [false, true] {
        for hasTarget in [false, true] {
            for damaged in [false, true] {
                for reverted in [nil, 859, 860, 861] as [Int?] {
                    let plan = UpgradePlan(available: available, build: 860, revertedFrom: reverted,
                                           hasTarget: hasTarget, damaged: damaged)
                    let deferred = reverted == 860 || reverted == 861
                    #expect(plan.offerUpdate == (available && !deferred))
                    #expect(plan.needsFiles == (available && (!hasTarget || damaged)))
                    #expect(plan.playIsDefault == (!available || deferred || !hasTarget || damaged))
                }
            }
        }
    }
}

@Test func upgradeSpaceEstimates() {
    #expect(UpgradePlan.spaceHint(hasTarget: true, selectedFolder: false).contains("3 GB"))
    #expect(UpgradePlan.spaceHint(hasTarget: false, selectedFolder: true).contains("another volume"))
    #expect(UpgradePlan.spaceHint(hasTarget: false, selectedFolder: false).contains("30 GB"))
}
