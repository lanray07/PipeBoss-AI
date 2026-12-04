import Foundation

enum NarrationVoicePolicy {
    static func voiceLanguage(for language: String, available: [String]) -> String? {
        let requested = language.replacingOccurrences(of: "_", with: "-")
        let preferred = ["zh-Hans": "zh-CN", "zh-Hant": "zh-TW"][requested] ?? requested
        if let exact = available.first(where: { $0.caseInsensitiveCompare(preferred) == .orderedSame }) { return exact }
        // Chinese script variants must not silently switch to a different script/region.
        if requested.hasPrefix("zh") { return nil }
        let code = Locale(identifier: requested).languageCode
        return available.first { Locale(identifier: $0).languageCode == code }
    }
}

#if canImport(UIKit) && canImport(SwiftUI)
import AVFoundation
import SwiftUI

@MainActor
final class Narration: NSObject, ObservableObject, AVSpeechSynthesizerDelegate {
    static let preferenceKey = "pipeboss.readAloudEnabled"
    @Published private(set) var activeID: UUID?
    @Published private(set) var isSpeaking = false
    @Published private(set) var errorMessage: String?
    private let synthesizer = AVSpeechSynthesizer()
    private var utterance: AVSpeechUtterance?

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    func voice(for language: String) -> AVSpeechSynthesisVoice? {
        let voices = AVSpeechSynthesisVoice.speechVoices()
        guard let selected = NarrationVoicePolicy.voiceLanguage(for: language, available: voices.map(\.language)) else { return nil }
        return voices.first { $0.language == selected }
    }

    func toggle(id: UUID, text: String, language: String) {
        if activeID == id { stop(); return }
        stop()
        guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              let voice = voice(for: language) else {
            errorMessage = AppContent.copy.narration.unavailable
            return
        }
        do {
            try AVAudioSession.sharedInstance().setCategory(.playback, mode: .spokenAudio, options: .duckOthers)
            try AVAudioSession.sharedInstance().setActive(true)
        } catch {
            errorMessage = AppContent.copy.narration.failed
            return
        }
        let next = AVSpeechUtterance(string: text)
        next.voice = voice
        next.rate = AVSpeechUtteranceDefaultSpeechRate
        utterance = next
        activeID = id
        errorMessage = nil
        synthesizer.speak(next)
    }

    func stop(id: UUID? = nil) {
        guard id == nil || activeID == id else { return }
        utterance = nil
        activeID = nil
        isSpeaking = false
        synthesizer.stopSpeaking(at: .immediate)
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didStart utterance: AVSpeechUtterance) {
        Task { @MainActor [weak self] in
            guard let self, self.utterance === utterance else { return }
            self.isSpeaking = true
        }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        Task { @MainActor [weak self] in
            guard let self, self.utterance === utterance else { return }
            self.stop()
        }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        Task { @MainActor [weak self] in
            guard let self, self.utterance === utterance else { return }
            self.stop()
            self.errorMessage = AppContent.copy.narration.failed
        }
    }
}

struct ReadAloudButton: View {
    let sources: [String]
    @EnvironmentObject private var narration: Narration
    @Environment(\.locale) private var locale
    @AppStorage(Narration.preferenceKey) private var enabled = true
    @State private var id = UUID()

    var body: some View {
        if enabled {
            VStack(alignment: .leading, spacing: 6) {
                Button {
                    let text = sources.map { L10n.text($0, language: locale.identifier) }.joined(separator: "\n")
                    narration.toggle(id: id, text: text, language: locale.identifier)
                } label: {
                    LLabel(narration.activeID == id ? AppContent.copy.narration.stop : AppContent.copy.narration.listen,
                           systemImage: narration.activeID == id ? "stop.circle" : "speaker.wave.2")
                }
                .buttonStyle(SecondaryActionButtonStyle())
                .disabled(narration.voice(for: locale.identifier) == nil)
                if narration.voice(for: locale.identifier) == nil {
                    LText(AppContent.copy.narration.unavailable).font(.caption)
                } else if let message = narration.errorMessage {
                    LText(message).font(.caption)
                }
            }
            .onDisappear { narration.stop(id: id) }
            .onChange(of: locale.identifier) { _, _ in narration.stop(id: id) }
            .onChange(of: enabled) { _, value in if !value { narration.stop(id: id) } }
        }
    }
}
#endif
