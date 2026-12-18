// Exercise isolated launcher installs and keep only requested or failed test workspaces.
import Foundation
import Testing
@testable import LauncherCore

private func withInstallRoot(_ requested: String?, run: (URL) async throws -> Void) async throws {
    if let requested {
        try await run(URL(fileURLWithPath: requested, isDirectory: true))
        return
    }
    let files = FileManager.default
    let root = files.temporaryDirectory.appendingPathComponent("launcher-\(UUID().uuidString).noindex", isDirectory: true)
    try files.createDirectory(at: root, withIntermediateDirectories: false)
    do {
        try await run(root)
    } catch {
        print("Retained failed launcher test at \(root.path)")
        throw error
    }
    try files.removeItem(at: root)
}

@Test func installRootRetention() async throws {
    let files = FileManager.default
    var scratch: URL?
    try await withInstallRoot(nil) { root in
        scratch = root
        #expect(root.pathExtension == "noindex")
        try Data([1]).write(to: root.appendingPathComponent("fixture"))
    }
    let created = try #require(scratch)
    #expect(!files.fileExists(atPath: created.path))

    let named = try tempDir("named-install")
    defer { try? files.removeItem(at: named) }
    let marker = named.appendingPathComponent("fixture")
    try Data([2]).write(to: marker)
    try await withInstallRoot(named.path) { root in
        #expect(root.path == named.path)
    }
    #expect(try Data(contentsOf: marker) == Data([2]))

    enum Stop: Error { case test }
    var failed: URL?
    do {
        try await withInstallRoot(nil) { root in
            failed = root
            throw Stop.test
        }
        Issue.record("Expected the failed install to propagate its error")
    } catch Stop.test {}
    let retained = try #require(failed)
    defer { try? files.removeItem(at: retained) }
    #expect(files.fileExists(atPath: retained.path))
}

/// End to end, what the launcher's Install button does, without its window: a release feed → the packs downloaded, checked and unpacked →
/// install.py from those packs on an extracted game folder → D2R Metal.app. Off unless DM_LAUNCHER_TEST_FEED (a manifest.json URL, e.g. a release
/// built with dm/tools/release_mac.sh --unsigned) and DM_LAUNCHER_TEST_GAME (a folder with ExeFS and RomFS) are set; it takes several minutes.
/// DM_LAUNCHER_TEST_ROOT (default: a temporary folder) holds the install, the app goes to <root>/Apps.noindex with bundle id
/// org.d2rmobile.mac.launchertest4, so nothing of a player's install or saves is touched.
@Test(.enabled(if: ProcessInfo.processInfo.environment["DM_LAUNCHER_TEST_FEED"] != nil && ProcessInfo.processInfo.environment["DM_LAUNCHER_TEST_GAME"] != nil),
      .timeLimit(.minutes(30)))
func installFromFeed() async throws {
    let env = ProcessInfo.processInfo.environment
    try await withInstallRoot(env["DM_LAUNCHER_TEST_ROOT"]) { root in
        try await installRelease(root: root, env: env)
    }
}

private func installRelease(root: URL, env: [String: String]) async throws {
    let paths = Paths(root: root), apps = root.appendingPathComponent("Apps.noindex", isDirectory: true)
    let (m, u) = try await Feed(override: URL(string: env["DM_LAUNCHER_TEST_FEED"]!)).latest()
    let (rt, tl) = try await Packs(paths: paths).ensure(m, from: u)
    try #require(FileManager.default.isExecutableFile(atPath: tl.appendingPathComponent("python/bin/python3").path))
    let engine = Engine(paths: paths, runtime: rt, tools: tl, appDir: apps, bundleID: "org.d2rmobile.mac.launchertest4")
    var code: Int32 = -1, steps: [String: String] = [:], errors: [String] = []
    for try await out in engine.run("install", input: .folder(URL(fileURLWithPath: env["DM_LAUNCHER_TEST_GAME"]!, isDirectory: true))) {
        switch out {
        case .event(let ev):
            if ev.event == "step", let s = ev.step, let st = ev.state { steps[s] = st; print("step \(s) \(st) \(ev.seconds.map { "\($0) s" } ?? "")") }
            if ev.event == "error", let msg = ev.msg { errors.append(msg) }
        case .exit(let c): code = c
        }
    }
    try #require(code == 0, "engine exit \(code): \(errors)")
    try #require(!steps.isEmpty && steps.values.allSatisfy { $0 == "done" || $0 == "kept" })
    try #require(FileManager.default.fileExists(atPath: apps.appendingPathComponent("D2R Metal.app/Contents/MacOS/D2RMobile").path))
}
