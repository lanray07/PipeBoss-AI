import StoreKit
import StoreKitTest
import XCTest
import UIKit
import SwiftUI
@testable import PipeBossAI

final class NarrationTests: XCTestCase {
    @MainActor
    func testAvailableVoiceStartsAndStops() async throws {
        let narration = Narration()
        guard narration.voice(for: "en") != nil else {
            throw XCTSkip("No English system voice installed on this Simulator")
        }
        let id = UUID()
        narration.toggle(id: id, text: "Practise plumbing safely. Read the training brief before you start.", language: "en")
        let deadline = Date().addingTimeInterval(15)
        while !narration.isSpeaking && narration.errorMessage == nil && Date() < deadline {
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        XCTAssertTrue(narration.isSpeaking, narration.errorMessage ?? "Speech did not start")
        XCTAssertEqual(narration.activeID, id)
        narration.stop()
        XCTAssertFalse(narration.isSpeaking)
        XCTAssertNil(narration.activeID)
    }

    @MainActor
    func testNarrationDoesNotStartOnInitialization() {
        let narration = Narration()
        XCTAssertNil(narration.activeID)
        XCTAssertNil(narration.errorMessage)
    }

    @MainActor
    func testUnavailableLanguageKeepsTextOnlyFallback() {
        let narration = Narration()
        narration.toggle(id: UUID(), text: "A training brief", language: "zz-ZZ")
        XCTAssertNil(narration.activeID)
        XCTAssertEqual(narration.errorMessage, AppContent.copy.narration.unavailable)
    }

    @MainActor
    func testEmptyBriefDoesNotActivateAudio() {
        let narration = Narration()
        narration.toggle(id: UUID(), text: " \n ", language: "en")
        XCTAssertNil(narration.activeID)
        narration.stop()
        XCTAssertNil(narration.activeID)
    }
}

final class PurchaseIntegrationTests: XCTestCase {
    @MainActor
    private func makeSession() throws -> SKTestSession {
        guard ProcessInfo.processInfo.environment["PIPEBOSS_HOSTED_UNIT_TESTS"] == "1" else {
            throw NSError(domain: "PipeBossStoreKitTest", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "Hosted tests must configure StoreKit before app-root initialization"])
        }
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "PipeBossAI", withExtension: "storekit"))
        let session = try SKTestSession(contentsOf: url)
        session.resetToDefaultState()
        session.clearTransactions()
        session.disableDialogs = true
        guard session.disableDialogs else {
            throw NSError(domain: "PipeBossStoreKitTest", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "Local StoreKit session could not disable dialogs; refusing to contact the App Store"])
        }
        return session
    }

    @MainActor
    private func loadedManager() async throws -> PurchaseManager {
        let manager = PurchaseManager()
        await manager.loadProducts()
        let deadline = Date().addingTimeInterval(15)
        while manager.isLoading && Date() < deadline {
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        XCTAssertFalse(manager.isLoading, "Product requests must leave loading state")
        XCTAssertEqual(Set(manager.products.map(\.id)), Set(AppContent.storeProducts.map(\.productID)))
        XCTAssertEqual(manager.missingProductCount, 0)
        return manager
    }

    @MainActor
    private func waitForAccess(_ manager: PurchaseManager, id: String, owned: Bool) async throws {
        let deadline = Date().addingTimeInterval(12)
        repeat {
            await manager.refreshPurchasedProducts()
            if manager.purchasedProductIDs.contains(id) == owned { return }
            try await Task.sleep(nanoseconds: 100_000_000)
        } while Date() < deadline
        XCTFail("Entitlement \(id) did not become \(owned ? "owned" : "unowned")")
    }

    @MainActor
    func testAllSixProductsLoadWithoutChangingFixturePrices() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let catalogue = try await Product.products(for: AppContent.storeProducts.map(\.productID))
        XCTAssertEqual(Set(catalogue.map(\.id)), Set(AppContent.storeProducts.map(\.productID)),
                       "Direct StoreKit catalogue must load before testing PurchaseManager")
        let manager = try await loadedManager()
        let prices: [String: Decimal] = [
            AppContent.ProductIDs.proMonthly: Decimal(string: "6.99")!,
            AppContent.ProductIDs.proYearly: Decimal(string: "49.99")!,
            AppContent.ProductIDs.cityExpansion: Decimal(string: "9.99")!,
            AppContent.ProductIDs.advancedTools: Decimal(string: "7.99")!,
            AppContent.ProductIDs.emergencyJobs: Decimal(string: "5.99")!,
            AppContent.ProductIDs.businessOwnerMode: Decimal(string: "11.99")!
        ]
        for product in manager.products {
            XCTAssertEqual(product.price, prices[product.id])
        }
    }

    @MainActor
    func testLocalSessionCreatesOnlyXcodeTransactions() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let id = AppContent.ProductIDs.cityExpansion
        let transaction = try await session.buyProduct(identifier: id, options: [])
        XCTAssertEqual(transaction.productID, id)
        XCTAssertEqual(transaction.environment, .xcode)
        XCTAssertEqual(session.allTransactions().filter { $0.productIdentifier == id }.count, 1)
        await transaction.finish()
    }

    @MainActor
    func testBothSubscriptionsPurchaseAndExpire() async throws {
        for id in [AppContent.ProductIDs.proMonthly, AppContent.ProductIDs.proYearly] {
            let session = try makeSession()
            defer { session.clearTransactions() }
            let manager = try await loadedManager()
            let product = try XCTUnwrap(manager.products.first { $0.id == id })
            await manager.purchase(product)
            XCTAssertEqual(manager.completedPurchaseID, id)
            XCTAssertNil(manager.errorMessage)
            try await waitForAccess(manager, id: id, owned: true)
            XCTAssertFalse(manager.isPurchasing)
            try session.expireSubscription(productIdentifier: id)
            try await waitForAccess(manager, id: id, owned: false)
        }
    }

    @MainActor
    func testEveryPackUnlocksContentAndRefundRemovesAccess() async throws {
        for id in [AppContent.ProductIDs.cityExpansion, AppContent.ProductIDs.advancedTools,
                   AppContent.ProductIDs.emergencyJobs, AppContent.ProductIDs.businessOwnerMode] {
            let session = try makeSession()
            defer { session.clearTransactions() }
            let manager = try await loadedManager()
            let product = try XCTUnwrap(manager.products.first { $0.id == id })
            await manager.purchase(product)
            XCTAssertEqual(manager.completedPurchaseID, id)
            try await waitForAccess(manager, id: id, owned: true)
            let defaults = try XCTUnwrap(UserDefaults(suiteName: "pipeboss.storekit.tests.\(UUID())"))
            let store = UserDefaultsProgressStore(defaults: defaults)
            defer { store.clear() }
            let game = GameViewModel(store: store)
            game.syncEntitlements(manager.purchasedProductIDs)
            if id == AppContent.ProductIDs.advancedTools {
                XCTAssertTrue(PackContent.specialistToolIDs.allSatisfy { game.ownsTool($0) })
            } else {
                let jobs = PackContent.jobs(for: id, in: game.jobs)
                XCTAssertFalse(jobs.isEmpty)
                XCTAssertTrue(jobs.allSatisfy { game.hasContentAccess(to: $0) })
            }
            let transaction = try XCTUnwrap(session.allTransactions().last { $0.productIdentifier == id })
            try session.refundTransaction(identifier: transaction.identifier)
            try await waitForAccess(manager, id: id, owned: false)
            game.syncEntitlements(manager.purchasedProductIDs)
            XCTAssertFalse(game.hasEntitlement(id))
            if id == AppContent.ProductIDs.advancedTools {
                XCTAssertFalse(PackContent.specialistToolIDs.contains { game.ownsTool($0) })
            } else {
                let paidJobs = PackContent.jobs(for: id, in: game.jobs).filter { !$0.isFreeStarterJob }
                XCTAssertFalse(paidJobs.isEmpty)
                XCTAssertFalse(paidJobs.contains { game.hasContentAccess(to: $0) })
            }
        }
    }

    @MainActor
    func testLaunchReconcilesHistoryWithoutPromptingOrRestoringRefundedPack() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let retained = AppContent.ProductIDs.emergencyJobs
        let refunded = AppContent.ProductIDs.businessOwnerMode
        let first = try await session.buyProduct(identifier: retained, options: [])
        await first.finish()
        let second = try await session.buyProduct(identifier: refunded, options: [])
        await second.finish()
        let purchase = try XCTUnwrap(session.allTransactions().last { $0.productIdentifier == refunded })
        try session.refundTransaction(identifier: purchase.identifier)
        let manager = PurchaseManager(synchronizePurchases: { XCTFail("Launch must never request authentication") })
        let launch = try XCTUnwrap(manager.launchReconciliation)
        await launch.value
        XCTAssertTrue(manager.hasRefreshedEntitlements)
        XCTAssertEqual(manager.purchasedProductIDs, [retained])
        XCTAssertFalse(manager.isRestoring)
        XCTAssertEqual(manager.restoreCount, 0)
    }

    @MainActor
    func testRelaunchAndRestoreRetainOwnedPack() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let manager = try await loadedManager()
        let id = AppContent.ProductIDs.cityExpansion
        let product = try XCTUnwrap(manager.products.first { $0.id == id })
        await manager.purchase(product)
        try await waitForAccess(manager, id: id, owned: true)
        let restoredManager = PurchaseManager()
        restoredManager.errorMessage = "Previous request failed"
        await restoredManager.restorePurchases()
        try await waitForAccess(restoredManager, id: id, owned: true)
        XCTAssertEqual(restoredManager.restoreCount, 1)
        XCTAssertFalse(restoredManager.isRestoring)
        XCTAssertNil(restoredManager.errorMessage)
        XCTAssertEqual(restoredManager.restoreNotice, AppContent.copy.paywall.restoreCompletedMessage)
    }

    @MainActor
    func testRestoreSyncFailureStillRefreshesVerifiedEntitlementsAndReportsCause() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let id = AppContent.ProductIDs.businessOwnerMode
        let manager = try await loadedManager()
        let product = try XCTUnwrap(manager.products.first { $0.id == id })
        await manager.purchase(product)
        try await waitForAccess(manager, id: id, owned: true)

        let restoring = PurchaseManager(synchronizePurchases: {
            throw StoreKitError.unknown
        }, observeTransactions: false)
        // Freeze its starting snapshot. Restore itself must refresh it,
        // even when Apple's synchronization fails after authentication.
        await restoring.refreshPurchasedProducts()
        let transaction = try XCTUnwrap(session.allTransactions().last { $0.productIdentifier == id })
        try session.refundTransaction(identifier: transaction.identifier)
        try await waitForAccess(manager, id: id, owned: false)
        await restoring.restorePurchases()
        XCTAssertFalse(restoring.purchasedProductIDs.contains(id), "Failed sync must still refresh verified entitlements, including refunds")
        XCTAssertEqual(restoring.restoreCount, 0, "An incomplete sync must never be counted as a successful restore")
        XCTAssertEqual(restoring.restoreFailureCode, "StoreKit.unknown")
        XCTAssertNotNil(restoring.errorMessage)
        XCTAssertFalse(restoring.errorMessage?.contains("account used to subscribe") ?? true)
        XCTAssertFalse(restoring.isRestoring)
        XCTAssertNil(restoring.restoreNotice)
    }

    @MainActor
    func testCancelledRestoreDoesNotReportFailureOrSuccess() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let manager = PurchaseManager(synchronizePurchases: { throw StoreKitError.userCancelled })
        await manager.restorePurchases()
        XCTAssertNil(manager.errorMessage)
        XCTAssertNil(manager.restoreFailureCode)
        XCTAssertEqual(manager.restoreCount, 0)
        XCTAssertFalse(manager.isRestoring)
        XCTAssertNil(manager.restoreNotice)
    }

    @MainActor
    func testFailedSyncLoadsExistingVerifiedPackWithoutClaimingSyncSucceeded() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let id = AppContent.ProductIDs.emergencyJobs
        let transaction = try await session.buyProduct(identifier: id, options: [])
        await transaction.finish()
        let manager = PurchaseManager(synchronizePurchases: { throw StoreKitError.unknown }, observeTransactions: false)
        XCTAssertTrue(manager.purchasedProductIDs.isEmpty)
        await manager.restorePurchases()
        XCTAssertTrue(manager.purchasedProductIDs.contains(id))
        XCTAssertEqual(manager.restoreCount, 0)
        XCTAssertNil(manager.restoreNotice)
        XCTAssertEqual(manager.restoreFailureCode, "StoreKit.unknown")
        XCTAssertNotNil(manager.errorMessage)
    }

    @MainActor
    func testRestoreNetworkFailureThenSuccessfulRetryClearsErrorAndConfirmsResult() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        var shouldFail = true
        let manager = PurchaseManager(synchronizePurchases: {
            if shouldFail { throw StoreKitError.networkError(URLError(.notConnectedToInternet)) }
        }, observeTransactions: false)
        await manager.restorePurchases()
        XCTAssertEqual(manager.restoreFailureCode, "Network.-1009")
        XCTAssertTrue(manager.errorMessage?.contains(AppContent.copy.paywall.restoreNetworkMessage) ?? false)
        XCTAssertEqual(manager.restoreCount, 0)
        shouldFail = false
        await manager.restorePurchases()
        XCTAssertNil(manager.restoreFailureCode)
        XCTAssertNil(manager.errorMessage)
        XCTAssertEqual(manager.restoreNotice, AppContent.copy.paywall.restoreNoPurchasesMessage)
        XCTAssertEqual(manager.restoreCount, 1)
        XCTAssertFalse(manager.isRestoring)
    }

    @MainActor
    func testRestoreDiagnosticsDoNotExposeUnderlyingUserInfo() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let manager = PurchaseManager(synchronizePurchases: {
            throw StoreKitError.systemError(NSError(domain: "StoreService", code: 7,
                userInfo: [NSLocalizedDescriptionKey: "PRIVATE_ACCOUNT_OR_TRANSACTION_DETAIL"]))
        }, observeTransactions: false)
        await manager.restorePurchases()
        XCTAssertEqual(manager.restoreFailureCode, "StoreService.7")
        XCTAssertFalse(manager.errorMessage?.contains("PRIVATE_ACCOUNT_OR_TRANSACTION_DETAIL") ?? true)
    }

    @MainActor
    func testFailedPurchaseDoesNotGrantAccessOrRemainBusy() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let manager = try await loadedManager()
        let previousID = AppContent.ProductIDs.cityExpansion
        let previousProduct = try XCTUnwrap(manager.products.first { $0.id == previousID })
        await manager.purchase(previousProduct)
        try await waitForAccess(manager, id: previousID, owned: true)
        session.failTransactionsEnabled = true
        let id = AppContent.ProductIDs.emergencyJobs
        let product = try XCTUnwrap(manager.products.first { $0.id == id })
        await manager.purchase(product)
        XCTAssertFalse(manager.isPurchasing)
        XCTAssertFalse(manager.purchasedProductIDs.contains(id))
        XCTAssertTrue(manager.purchasedProductIDs.contains(previousID))
        XCTAssertNil(manager.completedPurchaseID)
        XCTAssertNotNil(manager.errorMessage)
    }

    @MainActor
    func testRestoreAfterUnknownFailureConfirmsOnlyAfterSuccessfulSync() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        let id = AppContent.ProductIDs.businessOwnerMode
        _ = try await session.buyProduct(identifier: id, options: [])
        var calls = 0
        let manager = PurchaseManager(synchronizePurchases: {
            calls += 1
            if calls == 1 { throw StoreKitError.unknown }
        }, observeTransactions: false)
        await manager.restorePurchases()
        XCTAssertEqual(manager.restoreFailureCode, "StoreKit.unknown")
        XCTAssertNil(manager.restoreNotice)
        XCTAssertTrue(manager.purchasedProductIDs.contains(id))
        await manager.restorePurchases()
        XCTAssertEqual(calls, 2)
        XCTAssertNil(manager.restoreFailureCode)
        XCTAssertNil(manager.errorMessage)
        XCTAssertEqual(manager.restoreCount, 1)
        XCTAssertEqual(manager.restoreNotice, L10n.text(AppContent.copy.paywall.restoreCompletedMessage))
        XCTAssertFalse(manager.isRestoring)
    }

    @MainActor
    func testRestoreIgnoresReentrantRequests() async throws {
        let session = try makeSession()
        defer { session.clearTransactions() }
        var calls = 0
        var resume: CheckedContinuation<Void, Never>?
        let manager = PurchaseManager(synchronizePurchases: {
            calls += 1
            if calls == 1 { await withCheckedContinuation { resume = $0 } }
        }, observeTransactions: false)
        let first = Task { await manager.restorePurchases() }
        let deadline = Date().addingTimeInterval(5)
        while resume == nil && Date() < deadline { await Task.yield() }
        guard let resume else { first.cancel(); return XCTFail("Restore did not start") }
        XCTAssertTrue(manager.isRestoring)
        await manager.restorePurchases()
        resume.resume()
        XCTAssertEqual(calls, 1)
        await first.value
        XCTAssertEqual(manager.restoreCount, 1)
        XCTAssertFalse(manager.isRestoring)
    }
}

final class ReleaseReadinessTests: XCTestCase {
    @MainActor
    func testOfflineProgressSurvivesNewGameModel() throws {
        let suite = "PipeBossTests." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let game = GameViewModel(store: UserDefaultsProgressStore(defaults: defaults))
        game.completeOnboarding(name: "Apprentice")
        game.player.xp = 125
        game.training.recordEvent("test.offline")
        let reopened = GameViewModel(store: UserDefaultsProgressStore(defaults: try XCTUnwrap(UserDefaults(suiteName: suite))))
        XCTAssertTrue(reopened.player.hasCompletedOnboarding)
        XCTAssertEqual(reopened.player.name, "Apprentice")
        XCTAssertEqual(reopened.player.xp, 125)
        XCTAssertEqual(reopened.training.eventCounts["test.offline"], 1)
    }

    @MainActor
    func testStoreTextContrastInBothAppearances() {
        for appearance in [UIUserInterfaceStyle.light, .dark] {
            let traits = UITraitCollection(userInterfaceStyle: appearance)
            func luminance(_ color: UIColor) -> CGFloat {
                var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
                XCTAssertTrue(color.resolvedColor(with: traits).getRed(&r, green: &g, blue: &b, alpha: &a))
                func linear(_ x: CGFloat) -> CGFloat {
                    x <= 0.04045 ? x / 12.92 : pow((x + 0.055) / 1.055, 2.4)
                }
                return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
            }
            let background = luminance(UIColor(AppTheme.surface))
            for color in [UIColor.label, UIColor(AppTheme.ink), UIColor(AppTheme.muted),
                          UIColor(AppTheme.blue), UIColor(AppTheme.success), UIColor(AppTheme.danger)] {
                let text = luminance(color)
                let contrast = (max(text, background) + 0.05) / (min(text, background) + 0.05)
                XCTAssertGreaterThanOrEqual(contrast, 4.5, "Store text: \(color) in \(appearance)")
            }
        }
    }
}
