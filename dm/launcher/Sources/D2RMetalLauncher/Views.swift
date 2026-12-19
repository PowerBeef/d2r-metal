import LauncherCore
import SwiftUI
import UniformTypeIdentifiers

// The window, dark only (Theme.swift), in two layers as Liquid Glass asks. The content layer: a quiet backdrop and the game's page (what to do
// now: choosing the game files, the install steps, what's new, an error) in plain cards. The control layer, in regular Liquid Glass floating
// above it: the side panel with the installed game and every action, and the action bar with the one main button (the only tinted glass, red)
// and the status or the progress. The page scrolls under the action bar, which a soft scroll edge keeps legible.

struct ContentView: View {
    @Environment(LauncherModel.self) private var model

    var body: some View {
        @Bindable var model = model
        VStack(spacing: 0) {
            TopBar()
            // the page and its side panel keep a readable width on a large display (a 5K screen's window would otherwise stretch the cards and
            // the release notes across 2,000 points): capped and centered
            HStack(alignment: .top, spacing: 18) {
                ScrollView { MainPage().padding(.horizontal, 30).padding(.top, 22).padding(.bottom, 24).frame(maxWidth: .infinity, alignment: .leading) }
                    .scrollIndicators(.automatic)
                    .scrollEdgeEffectStyle(.soft, for: .bottom)
                SideColumn().frame(width: 272)
            }
            .padding(.trailing, 18)
            .safeAreaInset(edge: .bottom, spacing: 0) { ActionBar().padding(.horizontal, 18).padding(.top, 10).padding(.bottom, 18) }
            .frame(maxWidth: Theme.maxContentWidth).frame(maxWidth: .infinity)
        }
        .ignoresSafeArea(.container, edges: .top)   // the top bar shares its line with the window's buttons
        .background(Backdrop())
        .foregroundStyle(Theme.text)
        .frame(minWidth: 900, minHeight: 580)
        .preferredColorScheme(.dark)
        .task { await model.start() }
        .alert("Quit D2R Metal to continue?", isPresented: $model.quitGamePrompt) {
            Button("Quit D2R Metal") { Task { await model.quitGameAndContinue() } }
            Button("Cancel", role: .cancel) { model.cancelWaitingJob() }
        } message: {
            Text("D2R Metal is running, and its files are about to change. Leave your game first so your progress is saved; the launcher then quits it and goes on.")
        }
    }
}

// MARK: top bar

struct TopBar: View {
    var body: some View {
        HStack(spacing: 9) {
            Brand.icon.resizable().interpolation(.high).frame(width: 22, height: 22).accessibilityHidden(true)
            Text("D2R Metal").font(.headline)
            Text("Launcher").font(.body).foregroundStyle(Theme.text3)
            Spacer()
            Text("Version \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "development build")")
                .font(.subheadline).foregroundStyle(Theme.text3).lineLimit(1)
        }
        .padding(.leading, 86).padding(.trailing, 20)   // the window's buttons sit at the left of this bar
        .frame(height: 52)
    }
}

// MARK: the main page

struct MainPage: View {
    @Environment(LauncherModel.self) private var model
    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            VStack(alignment: .leading, spacing: 5) {
                Text("Diablo II: Resurrected").font(.largeTitle.weight(.semibold))
                Text("With Reign of the Warlock · built on this Mac from your own copy of the game").font(.body).foregroundStyle(Theme.text2)
            }
            if let notice = model.launcherNotice { Notice(kind: .warn, text: notice, link: ("Releases page", "https://github.com/PowerBeef/d2r-metal/releases")) }
            switch model.phase {
            case .loading: ProgressView().controlSize(.small).frame(maxWidth: .infinity, minHeight: 120)
            case .welcome: SetupCards()
            case .working: StepsCard()
            case .home: WhatsNewCard()
            case .failed(let text): ErrorCard(text: text)
            }
        }
    }
}

/// A line of warning, error or information above a page's cards
struct Notice: View {
    enum Kind { case info, warn, error }
    let kind: Kind, text: String
    var link: (String, String)?
    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Image(systemName: kind == .info ? "info.circle.fill" : "exclamationmark.triangle.fill")
                .foregroundStyle(kind == .info ? Theme.text2 : kind == .warn ? Theme.warn : Theme.bad).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 6) {
                Text(text).font(.body).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                if let link, let u = URL(string: link.1) { Link(destination: u) { Label(link.0, systemImage: "arrow.up.right") }.font(.body).foregroundStyle(Theme.text2) }
            }
        }
        .padding(14).frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Theme.surface))
        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(kind == .info ? Theme.line : (kind == .warn ? Theme.warn : Theme.bad).opacity(0.45)))
        .accessibilityElement(children: .combine)
    }
}

// MARK: first install

struct SetupCards: View {
    @Environment(LauncherModel.self) private var model
    // which selector the file panel is for: kept apart from the panel's own flag, which SwiftUI resets before it hands over the chosen file
    @State private var target: LauncherModel.Slot = .base
    @State private var showPanel = false
    @State private var otherFiles = false
    @State private var dropTargeted = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            if model.latest == nil, let e = model.feedError {
                Notice(kind: .info, text: "Can't check for releases. " + (model.online ? e : "This Mac is offline; the launcher tries again when it's back."))
            }
            if model.installed != nil {
                Button(LauncherText.dmLauncherBack) { model.backToInstalledGame() }
                    .keyboardShortcut(.cancelAction)
                if model.upgrade.needsFiles {
                    Notice(kind: .info, text: String(format: LauncherText.dmLauncherSelect, GameFileCheck.requiredUpdate))
                }
            }
            if let why = model.gameDamaged {
                Notice(kind: .warn, text: "Your game files are damaged or incomplete (\(why)). Choose your game packages or an extracted folder again; the damaged files are replaced.")
            }
            if model.hasGameFiles && model.gameDamaged == nil && model.nothingChosen && !otherFiles {
                VStack(alignment: .leading, spacing: 10) {
                    SectionTitle(text: "Finish installing")
                    VStack(alignment: .leading, spacing: 14) {
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Image(systemName: "checkmark.circle.fill").foregroundStyle(Theme.ok).accessibilityHidden(true)
                            VStack(alignment: .leading, spacing: 3) {
                                Text("Your game files are on this Mac").font(.body.weight(.medium))
                                Text("From the install that stopped. Continue picks up where it left off; the files are checked again first.")
                                    .font(.body).foregroundStyle(Theme.text2).fixedSize(horizontal: false, vertical: true)
                            }
                        }
                        Button("Use Other Game Files…") { otherFiles = true }.buttonStyle(.glass)
                    }
                    .card()
                }
            } else {
                VStack(alignment: .leading, spacing: 10) {
                    SectionTitle(text: "Your game files")
                    VStack(spacing: 0) {
                        row(.base, title: "Base game", detail: "The game package, .nsp or .xci")
                        Hairline()
                        row(.update, title: "Update 1.0.35.0",
                            detail: model.baseGame?.pathExtension.lowercased() == "xci" ? "Not needed if your .xci already holds it" : "The update package (v2228224), .nsp")
                        Hairline()
                        row(.dlc, title: "Reign of the Warlock", detail: "Optional: its data already ships in the update")
                        Hairline()
                        row(.keys, title: "prod.keys", detail: "The keys of your own console")
                    }
                    .padding(.horizontal, 16).padding(.vertical, 4)
                    .background(RoundedRectangle(cornerRadius: 12).fill(Theme.surface))
                    .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(dropTargeted ? Theme.accent : Theme.line))
                    .dropDestination(for: URL.self) { urls, _ in drop(urls); return true } isTargeted: { dropTargeted = $0 }
                    HStack(spacing: 10) {
                        if model.folder != nil {
                            row(.folder, title: "Extracted folder", detail: "").padding(.horizontal, 16).card(padding: 0)
                        } else {
                            Text("Already extracted (ExeFS and RomFS)?").font(.body).foregroundStyle(Theme.text2)
                            Button("Choose a Folder…") { pick(.folder) }.buttonStyle(.glass)
                        }
                    }
                    Text(String(format: LauncherText.dmLauncherFiles, GameFileCheck.requiredUpdate))
                        .font(.callout).foregroundStyle(Theme.text3).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .fileImporter(isPresented: $showPanel, allowedContentTypes: target == .folder ? [.folder] : [.item], allowsMultipleSelection: false) { result in
            guard case .success(let urls) = result, let url = urls.first else { return }
            model.choose(url, for: target)
        }
    }

    private func pick(_ slot: LauncherModel.Slot) { target = slot; showPanel = true }

    private func row(_ slot: LauncherModel.Slot, title: String, detail: String) -> some View {
        FileRow(title: title, detail: detail, value: model.url(slot), verdict: model.verdicts[slot], checking: model.checking.contains(slot),
                choose: { pick(slot) }, clear: { model.clear(slot) })
    }

    /// Drops: prod.keys by its extension, packages by the title id or version tag in their names, else the first empty selector
    private func drop(_ urls: [URL]) {
        for u in urls {
            switch u.pathExtension.lowercased() {
            case "keys": model.choose(u, for: .keys)
            case "nsp", "xci":
                if let slot = LauncherModel.slot(for: u) { model.choose(u, for: slot) }
                else if model.baseGame == nil { model.choose(u, for: .base) } else if model.gameUpdate == nil { model.choose(u, for: .update) } else { model.choose(u, for: .dlc) }
            default: if (try? u.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true { model.choose(u, for: .folder) }
            }
        }
    }
}

/// One selector: what it is, the file chosen and what its check found, and the buttons to choose and clear. Three lines are always reserved,
/// so a row keeps its height when a file is chosen or its check line appears
struct FileRow: View {
    let title: String, detail: String
    let value: URL?
    let verdict: GameFileCheck.Verdict?
    let checking: Bool
    let choose: () -> Void
    let clear: () -> Void
    var body: some View {
        HStack(spacing: 12) {
            CheckMark(verdict: verdict, checking: checking).frame(width: 18)
            ZStack(alignment: .leading) {
                VStack(alignment: .leading, spacing: 2) { Text(verbatim: " ").font(.body); Text(verbatim: " ").font(.callout); Text(verbatim: " ").font(.subheadline) }.hidden()
                VStack(alignment: .leading, spacing: 2) {
                    Text(title).font(.body.weight(.medium))
                    Text(value?.lastPathComponent ?? detail).font(.callout).foregroundStyle(Theme.text2)
                        .lineLimit(1).truncationMode(.middle).help(value?.path ?? detail)
                    if value != nil, let verdict { VerdictText(verdict: verdict) }
                }
            }
            Spacer(minLength: 8)
            if value != nil {
                Button("Clear", systemImage: "xmark", action: clear).labelStyle(.iconOnly).buttonStyle(.plain).foregroundStyle(Theme.text3)
                    .accessibilityLabel("Clear \(title)").help("Clear")
            }
            Button(value == nil ? "Choose…" : "Change…", action: choose).buttonStyle(.glass)
                .accessibilityLabel(value == nil ? "Choose \(title)" : "Change \(title)")
        }
        .padding(.vertical, 10)
    }
}

/// The result of a file's check: green when it is the right file, red when it is not, a spinner while checking, an empty circle before
struct CheckMark: View {
    let verdict: GameFileCheck.Verdict?
    let checking: Bool
    var body: some View {
        switch verdict {
        case _ where checking: ProgressView().controlSize(.mini).accessibilityLabel("Checking")
        case .ok?, .note?: Image(systemName: "checkmark.circle.fill").foregroundStyle(Theme.ok).accessibilityLabel("Checked")
        case .wrong?, .elsewhere?: Image(systemName: "xmark.circle.fill").foregroundStyle(Theme.bad).accessibilityLabel("Not usable")
        case nil: Image(systemName: "circle").foregroundStyle(Theme.text3).accessibilityHidden(true)
        }
    }
}

/// The check's one line (never wrapped, so the row keeps its height; the whole text is in the tooltip)
struct VerdictText: View {
    let verdict: GameFileCheck.Verdict
    var body: some View {
        let (text, color): (String, Color) = switch verdict {
        case .ok(let s): (s, Theme.ok)
        case .note(let s): (s, Theme.warn)
        case .wrong(let s), .elsewhere(_, let s): (s, Theme.bad)
        }
        Text(text).font(.subheadline).foregroundStyle(color).lineLimit(1).truncationMode(.tail).help(text)
    }
}

// MARK: running

struct StepsCard: View {
    @Environment(LauncherModel.self) private var model
    var body: some View {
        let done = model.steps.filter { $0.state == .done || $0.state == .kept }.count
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: model.stopping ? "Stopping…" : model.steps.isEmpty ? model.working : "\(model.working) · \(done) of \(model.steps.count) steps")
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(model.steps.enumerated()), id: \.element.id) { i, step in
                    if i > 0 { Hairline() }
                    StepLine(step: step)
                }
            }
            .padding(.horizontal, 16).padding(.vertical, 2)
            .background(RoundedRectangle(cornerRadius: 12).fill(Theme.surface))
            .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Theme.line))
            Text(model.stopping ? "Waiting for the running step to stop cleanly." : "You can keep using your Mac. If you stop or quit, the next run continues where this one stopped.")
                .font(.callout).foregroundStyle(Theme.text3)
        }
    }
}

struct StepLine: View {
    let step: StepRow
    var body: some View {
        HStack(spacing: 12) {
            Group {
                switch step.state {
                case .waiting: Circle().strokeBorder(Theme.text3, lineWidth: 1.2).frame(width: 13, height: 13)
                case .running: ProgressView().controlSize(.mini).tint(Theme.accent)
                case .done: Image(systemName: "checkmark").font(.callout.weight(.bold)).foregroundStyle(Theme.text2)
                case .kept: Image(systemName: "checkmark").font(.callout.weight(.regular)).foregroundStyle(Theme.text3)
                case .failed: Image(systemName: "xmark").font(.callout.weight(.bold)).foregroundStyle(Theme.bad)
                }
            }
            .frame(width: 18)
            Text(step.title).font(.body.weight(step.state == .running ? .semibold : .regular))
                .foregroundStyle(step.state == .waiting ? Theme.text3 : step.state == .running ? Theme.text : Theme.text2)
            Spacer()
            trailing.font(.callout).foregroundStyle(Theme.text3).monospacedDigit()
        }
        .padding(.vertical, 9)
        // the running step carries the accent: a short red mark at its leading edge
        .overlay(alignment: .leading) {
            if step.state == .running { Capsule().fill(Theme.accent).frame(width: 3, height: 16).offset(x: -10).accessibilityHidden(true) }
        }
        .accessibilityElement(children: .combine)
        .accessibilityValue(stateText)
    }

    @ViewBuilder private var trailing: some View {
        if step.state == .running, step.total > 0 {
            Text(step.id == "download" || step.id == "ldownload" ? "\(step.done) of \(step.total) MB" : "\(step.done) of \(step.total)")
        } else if step.state == .kept {
            Text("Up to date")
        } else if let s = step.seconds, step.state == .done {
            Text(s < 60 ? "\(Int(s.rounded())) s" : "\(Int((s / 60).rounded())) min")
        }
    }

    private var stateText: String {
        switch step.state {
        case .waiting: "waiting"
        case .running: step.total > 0 ? "running, \(step.done) of \(step.total)" : "running"
        case .done: "done"
        case .kept: "up to date"
        case .failed: "failed"
        }
    }
}

// MARK: installed

struct WhatsNewCard: View {
    @Environment(LauncherModel.self) private var model
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let l = model.latest {
                SectionTitle(text: model.updateAvailable ? "Version \(l.version) is available" : "What's new in version \(l.version)")
                if model.upgrade.needsFiles {
                    Notice(kind: .info, text: String(format: LauncherText.dmLauncherRequirement, GameFileCheck.requiredUpdate))
                }
                VStack(alignment: .leading, spacing: 12) {
                    NotesText(blocks: ReleaseNotes.blocks(l.notes))
                        .frame(maxWidth: 720, alignment: .leading)   // a readable line length in a wide window
                    HStack {
                        Link(destination: URL(string: "https://github.com/PowerBeef/d2r-metal/releases")!) { Label("Release notes on GitHub", systemImage: "arrow.up.right") }
                            .font(.body).foregroundStyle(Theme.text2)
                        Spacer()
                        if !l.date.isEmpty { Text("Released \(l.date)").font(.callout).foregroundStyle(Theme.text3) }
                    }
                }
                .card()
                if model.updateAvailable && !model.upgrade.offerUpdate {
                    Text("You went back to the previous version. Update from the side column when you want.").font(.callout).foregroundStyle(Theme.text3)
                }
            } else if let e = model.feedError {
                Notice(kind: .info, text: "Couldn't check for updates: \(e)")
            } else {
                Text("Checking for updates…").font(.body).foregroundStyle(Theme.text2)
            }
        }
    }

}

/// The release notes, block by block (ReleaseNotes): headings as the card's own small titles, list items hanging from their markers, tables on a
/// grid. List items sit closer together than paragraphs, and a heading gets more room above it than below
struct NotesText: View {
    let blocks: [NotesBlock]
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(blocks.enumerated()), id: \.offset) { i, b in
                block(b).padding(.top, i == 0 ? 0 : gap(blocks[i - 1], b))
            }
        }
        .textSelection(.enabled)
    }

    private func gap(_ before: NotesBlock, _ b: NotesBlock) -> CGFloat {
        switch (before, b) {
        case (_, .heading): 16
        case (.heading, _): 6
        case (.item, .item): 5
        default: 10
        }
    }

    @ViewBuilder private func block(_ b: NotesBlock) -> some View {
        switch b {
        case .heading(let t):
            Text(t).font(.headline).foregroundStyle(Theme.text).accessibilityAddTraits(.isHeader)
        case .paragraph(let t):
            Text(t).font(.body).lineSpacing(3).fixedSize(horizontal: false, vertical: true)
        case .item(let depth, let marker, let t):
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(marker).font(.body).foregroundStyle(Theme.text2).frame(width: 18, alignment: .trailing).accessibilityHidden(marker.isEmpty)
                Text(t).font(.body).lineSpacing(3).fixedSize(horizontal: false, vertical: true)
            }
            .padding(.leading, CGFloat(depth) * 26)
        case .quote(let t):
            Text(t).font(.body).lineSpacing(3).foregroundStyle(Theme.text2).fixedSize(horizontal: false, vertical: true)
                .padding(.leading, 12).overlay(alignment: .leading) { Theme.line.frame(width: 2) }
        case .code(let s):
            Text(s).font(.callout.monospaced()).fixedSize(horizontal: false, vertical: true).padding(10)
                .frame(maxWidth: .infinity, alignment: .leading).background(RoundedRectangle(cornerRadius: 8).fill(Theme.raised))
        case .table(let header, let rows):
            Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 18, verticalSpacing: 6) {
                GridRow { ForEach(header.indices, id: \.self) { Text(header[$0]).font(.callout.weight(.semibold)).foregroundStyle(Theme.text2) } }
                ForEach(rows.indices, id: \.self) { r in
                    GridRow { ForEach(rows[r].indices, id: \.self) { Text(rows[r][$0]).font(.callout).fixedSize(horizontal: false, vertical: true) } }
                }
            }
        }
    }
}

struct ErrorCard: View {
    @Environment(LauncherModel.self) private var model
    let text: String
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(text: "Something went wrong")
            VStack(alignment: .leading, spacing: 14) {
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Theme.bad).accessibilityHidden(true)
                    Text(text).font(.body).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                }
                if model.hasLog { Button("Show Log") { model.showLog() }.buttonStyle(.glass) }
            }
            .card()
            Text("Nothing is lost: fix what is described above, then try again. The log has the details; please attach it to an issue.")
                .font(.callout).foregroundStyle(Theme.text3)
        }
    }
}

// MARK: side column

struct SideColumn: View {
    @Environment(LauncherModel.self) private var model
    @State private var confirmRemove = false

    var body: some View {
        // the panel hugs what it holds, and scrolls only when the window is too short for it
        ViewThatFits(in: .vertical) {
            panel
            ScrollView { panel }.scrollIndicators(.never)
        }
        .glassEffect(.regular, in: .rect(cornerRadius: 20))
        .padding(.top, 18).padding(.bottom, 4)
        .frame(maxHeight: .infinity, alignment: .top)
        .confirmationDialog("Move the game files and D2R Metal to the Trash?", isPresented: $confirmRemove) {
            Button("Move to Trash", role: .destructive) { model.removeGameData() }
        } message: {
            Text("Your characters and settings are kept: they are stored separately and are not touched.")
        }
    }

    private var panel: some View {
        let idle = !model.busy
        return VStack(alignment: .leading, spacing: 18) {
                VStack(alignment: .leading, spacing: 10) {
                    SectionTitle(text: "Installed")
                    if let i = model.installed {
                        info("Version", "\(i.version)", detail: "build \(i.build)")
                        info("Location", model.installedApp.deletingLastPathComponent().path.replacingOccurrences(of: NSHomeDirectory(), with: "~"), path: true)
                    } else {
                        Text("Not installed yet").font(.body).foregroundStyle(Theme.text2)
                    }
                }
                .padding(.horizontal, 6)
                Hairline().padding(.horizontal, 6)
                VStack(alignment: .leading, spacing: 2) {
                    SectionTitle(text: "Manage").padding(.horizontal, 6).padding(.bottom, 6)
                    ActionRow("Check for Updates", symbol: "arrow.triangle.2.circlepath") { Task { await model.checkForUpdates() } }.disabled(!idle)
                    if model.installed != nil {
                        if model.updateAvailable && !model.upgrade.offerUpdate, let l = model.latest {
                            ActionRow("Update to \(l.version)", symbol: "arrow.down.circle") { model.update() }.disabled(!idle)
                        } else if !model.upgrade.playIsDefault {
                            ActionRow("Play Without Updating", symbol: "play") { model.play() }.disabled(!idle)
                        }
                        ActionRow("Repair", symbol: "wrench.and.screwdriver") { model.repair() }.disabled(!idle)
                        if model.canRevert { ActionRow("Previous Version", symbol: "clock.arrow.circlepath", help: "Go back to the version before the last update") { model.revert() }.disabled(!idle) }
                        ActionRow("Show in Finder", symbol: "folder") { model.showGame() }
                    }
                    if model.hasLog { ActionRow("Show Log", symbol: "doc.text.magnifyingglass") { model.showLog() } }
                    if model.hasGameData {
                        ActionRow("Remove the Game…", symbol: "trash", destructive: true) { confirmRemove = true }.disabled(!idle)
                    }
                }
            }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func info(_ label: String, _ value: String, detail: String? = nil, path: Bool = false) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.callout).foregroundStyle(Theme.text3)
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(value).font(.body).lineLimit(path ? 2 : 1).truncationMode(.middle).textSelection(.enabled).help(value)
                if let detail { Text(detail).font(.callout).foregroundStyle(Theme.text3) }
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// One action in the side panel: a symbol and a label, a quiet highlight under the pointer
struct ActionRow: View {
    let title: String, symbol: String
    var help: String? = nil
    var destructive = false
    let action: () -> Void
    @Environment(\.isEnabled) private var enabled
    @State private var hover = false

    init(_ title: String, symbol: String, help: String? = nil, destructive: Bool = false, action: @escaping () -> Void) {
        self.title = title; self.symbol = symbol; self.help = help; self.destructive = destructive; self.action = action
    }

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: symbol).symbolRenderingMode(.hierarchical).frame(width: 18)
                    .foregroundStyle(destructive ? Theme.bad : Theme.text2)
                Text(title).foregroundStyle(destructive ? Theme.bad : Theme.text)
                Spacer(minLength: 0)
            }
            .font(.body)
            .padding(.horizontal, 6).padding(.vertical, 6)
            .background(RoundedRectangle(cornerRadius: 8).fill(.white.opacity(hover && enabled ? 0.08 : 0)))
            .contentShape(RoundedRectangle(cornerRadius: 8))
        }
        .buttonStyle(.plain)
        .opacity(enabled ? 1 : 0.4)
        .onHover { hover = $0 }
        .help(help ?? title)
    }
}

// MARK: the action bar

struct ActionBar: View {
    @Environment(LauncherModel.self) private var model
    var body: some View {
        HStack(spacing: 18) {
            primary
            status.frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(10).padding(.trailing, 10)
        .glassEffect(.regular, in: .rect(cornerRadius: 22))
    }

    /// The one main action: Install / Continue / Try Again, Play / Update, Stop while a job runs, Back after a failure
    @ViewBuilder private var primary: some View {
        switch model.phase {
        case .loading: main("Play") {}.disabled(true)
        case .welcome:
            if model.latest == nil && model.feedError != nil { main("Try Again") { model.refresh() } }
            else if model.canContinue { main("Continue") { model.install() }.disabled(model.latest == nil) }
            else { main(model.updateAvailable ? "Update" : "Install") { model.install() }.disabled(!model.gameInputReady || model.latest == nil) }
        case .home:
            if model.upgrade.playIsDefault {
                main("Play") { model.play() }
                if model.upgrade.offerUpdate {
                    Button(LauncherText.dmLauncherChoose) { model.update() }.buttonStyle(.glass).controlSize(.large)
                }
            } else { main("Update") { model.update() } }
        case .working:
            Button { model.cancel() } label: { Text(model.stopping ? "Stopping…" : "Stop").font(.title3.weight(.semibold)).frame(minWidth: 132) }
                .buttonStyle(.glass).controlSize(.extraLarge)
                .keyboardShortcut(.cancelAction).disabled(model.stopping)
                .help("Stop (Esc, or Command-period); the next run continues where this one stopped")
        case .failed:
            main("Back") { model.readState(); model.phase = model.installed == nil ? .welcome : .home }
        }
    }

    private func main(_ title: String, action: @escaping () -> Void) -> some View {
        // the only tinted glass in the window: the primary action, in the accent red
        Button(action: action) { Text(title).font(.title3.weight(.semibold)).frame(minWidth: 132) }
            .buttonStyle(.glassProminent).tint(Theme.accent).controlSize(.extraLarge).keyboardShortcut(.defaultAction)
    }

    @ViewBuilder private var status: some View {
        switch model.phase {
        case .loading: Text("Checking…").font(.body).foregroundStyle(Theme.text2)
        case .working:
            VStack(alignment: .leading, spacing: 7) {
                HStack(alignment: .firstTextBaseline) {
                    Text(model.stopping ? "Stopping…" : model.runningStep?.title ?? model.working).font(.body.weight(.medium)).lineLimit(1)
                    Spacer()
                    if !model.stopping, let eta = model.etaText { Text(eta).font(.callout).foregroundStyle(Theme.text3).monospacedDigit() }
                }
                ProgressBar(value: model.overallProgress)
            }
        default:
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.body.weight(.medium)).lineLimit(1)
                Text(detail).font(.callout).foregroundStyle(Theme.text2).lineLimit(1).truncationMode(.tail)
            }
        }
    }

    private var title: String {
        switch model.phase {
        case .welcome: model.latest == nil && model.feedError != nil ? "Can't check for releases" : model.canContinue ? "Ready to continue" : model.gameInputReady ? "Ready to install" : "Choose your game files"
        case .home: model.installed.map { "D2R Metal \($0.version)" } ?? ""
        case .failed: "Something went wrong"
        default: ""
        }
    }
    private var detail: String {
        switch model.phase {
        case .welcome:
            if model.latest == nil, model.feedError != nil { return model.online ? "GitHub can't be reached" : "This Mac is offline" }
            let space = UpgradePlan.spaceHint(hasTarget: model.canContinue, selectedFolder: model.folder != nil)
            return model.latest.map { String(format: LauncherText.dmLauncherVersion, $0.version, space) } ?? "Checking for releases…"
        case .home:
            if model.upgrade.needsFiles { return String(format: LauncherText.dmLauncherShort, GameFileCheck.requiredUpdate) }
            return model.upgrade.offerUpdate ? "Version \(model.latest?.version ?? "") is ready to install"
                : model.updateAvailable ? "Version \(model.latest?.version ?? "") is available"
                : model.feedError != nil ? "Couldn't check for updates" : model.latest == nil ? "Checking for updates…" : "Up to date"
        case .failed: return "Nothing is lost; the page above says what happened"
        default: return ""
        }
    }
}

/// A thin progress bar in the accent red
struct ProgressBar: View {
    let value: Double
    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.raised)
                Capsule().fill(Theme.accent).frame(width: max(4, g.size.width * min(max(value, 0), 1)))
            }
        }
        .frame(height: 4)
        .accessibilityElement().accessibilityLabel("Progress").accessibilityValue("\(Int((value * 100).rounded())) percent")
    }
}
