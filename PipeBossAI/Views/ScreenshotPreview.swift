#if DEBUG
import SwiftUI

// Debug-only launch fixture for real Simulator screenshots, never entitlement bypass in Release.
struct ScreenshotPreview: View {
    let screen: String
    @StateObject private var game: GameViewModel
    @StateObject private var simulation: JobSimulationViewModel
    @StateObject private var purchaseManager = PurchaseManager()

    init(screen: String) {
        self.screen = screen
        let suite = "pipeboss.screenshot.preview"
        let defaults = UserDefaults(suiteName: suite)!
        defaults.removePersistentDomain(forName: suite)
        let model = GameViewModel(store: UserDefaultsProgressStore(defaults: defaults))
        model.completeOnboarding(name: "Alex")
        model.player.xp = 960
        model.player.coins = 1840
        model.player.ownedToolIDs += ["pipe-cutter", "drain-auger", "pressure-gauge"]
        model.syncEntitlements([AppContent.ProductIDs.proMonthly])
        for (index, job) in AppContent.jobs.prefix(5).enumerated() {
            let diagnosis = index == 0 ? job.diagnosisQuestion.options.first { $0.id != job.diagnosisQuestion.correctOptionID }!.id : job.diagnosisQuestion.correctOptionID
            let repair = index == 0 ? job.repairOptions.first { $0.id != job.correctRepairID }!.id : job.correctRepairID
            model.recordTraining(job: job, diagnosisID: diagnosis, repairID: repair, mode: .career)
        }
        if screen.hasPrefix("pack-") {
            model.syncEntitlements([AppContent.ProductIDs.businessOwnerMode, AppContent.ProductIDs.emergencyJobs])
        }
        let job = AppContent.jobs[0]
        let simulation = JobSimulationViewModel(job: job)
        simulation.selectedToolIDs = Set(job.requiredTools)
        if screen == "result" {
            simulation.phase = .repair
            simulation.selectedDiagnosisID = job.diagnosisQuestion.correctOptionID
            simulation.diagnosisWasCorrect = true
            simulation.selectedRepairID = job.correctRepairID
            // Prepare the result before either model is observed by the view tree.
            simulation.confirmRepair(using: model)
        } else {
            simulation.phase = .diagnose
        }
        _game = StateObject(wrappedValue: model)
        _simulation = StateObject(wrappedValue: simulation)
    }

    var body: some View {
        NavigationStack {
            switch screen {
            case "diagnosis", "result": JobSimulationView(game: game, previewModel: simulation)
            case "skills": SkillsView(game: game)
            case "tools": ToolInventoryView(game: game)
            case "learning": LearningCardsView(game: game)
            case "pack-light", "pack-dark", "pack-large":
                ZStack {
                    PipeBackground()
                    ScrollView {
                        VStack(spacing: 16) {
                            RestorePurchasesButton(purchaseManager: purchaseManager)
                            ForEach(AppContent.storeProducts.filter { $0.kind == .nonConsumable }.reversed()) { product in
                                PackStoreRow(product: product, game: game, purchaseManager: purchaseManager)
                            }
                        }.sectionSpacing().padding(.vertical, 20)
                    }
                }
                .dynamicTypeSize(screen == "pack-large" ? .accessibility2 : .large)
            case "packs": BusinessUpgradeView(game: game, purchaseManager: purchaseManager)
            default: DashboardView(game: game)
            }
        }.tint(AppTheme.orange)
    }
}
#endif
