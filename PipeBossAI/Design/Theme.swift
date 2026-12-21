import SwiftUI
import UIKit

enum AppTheme {
    static let navy = Color(red: 0.04, green: 0.10, blue: 0.18)
    static let deepNavy = Color(red: 0.02, green: 0.06, blue: 0.12)
    // Keep hero and filled controls dark in both appearances. Text and surfaces
    // resolve against the window's traits, including while a store sheet is open.
    private static func adaptive(_ light: Int, _ dark: Int) -> Color {
        Color(uiColor: UIColor { traits in
            let rgb = traits.userInterfaceStyle == .dark ? dark : light
            return UIColor(red: CGFloat(rgb >> 16) / 255,
                           green: CGFloat((rgb >> 8) & 255) / 255,
                           blue: CGFloat(rgb & 255) / 255, alpha: 1)
        })
    }

    static let filledBlue = Color(red: 0.05, green: 0.32, blue: 0.71)
    static let blue = adaptive(0x084FAF, 0x84C5FF)
    static let sky = Color(red: 0.20, green: 0.66, blue: 0.94)
    static let orange = adaptive(0xA83C04, 0xFFAA66)
    static let amber = Color(red: 1.00, green: 0.70, blue: 0.25)
    static let ink = adaptive(0x172133, 0xF3F7FF)
    static let muted = adaptive(0x48596F, 0xB8C9DF)
    static let surface = adaptive(0xFAFCFF, 0x152438)
    static let line = adaptive(0xD6E0F0, 0x425772)
    static let success = adaptive(0x006640, 0x64E6AC)
    static let danger = adaptive(0xB31821, 0xFF9298)

    static let pageGradient = LinearGradient(
        colors: [adaptive(0xEFF9FF, 0x081524), adaptive(0xFAFCFF, 0x0B192B)],
        startPoint: .topLeading,
        endPoint: .bottomTrailing
    )

    static let heroGradient = LinearGradient(
        colors: [deepNavy, navy, filledBlue],
        startPoint: .topLeading,
        endPoint: .bottomTrailing
    )
}

struct CardModifier: ViewModifier {
    func body(content: Content) -> some View {
        content
            .padding(16)
            .foregroundStyle(AppTheme.ink)
            .background(AppTheme.surface)
            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .stroke(AppTheme.line.opacity(0.8), lineWidth: 1)
            }
            .shadow(color: AppTheme.navy.opacity(0.08), radius: 16, x: 0, y: 8)
    }
}

extension View {
    func pipeCard() -> some View {
        modifier(CardModifier())
    }

    func sectionSpacing() -> some View {
        padding(.horizontal, 20)
    }
}

struct PrimaryActionButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 14)
            .background(configuration.isPressed ? Color(red: 0.51, green: 0.15, blue: 0.01) : Color(red: 0.72, green: 0.25, blue: 0.02))
            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            .scaleEffect(configuration.isPressed ? 0.98 : 1.0)
            .animation(.spring(response: 0.25, dampingFraction: 0.8), value: configuration.isPressed)
    }
}

struct SecondaryActionButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(AppTheme.blue)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 13)
            .background(configuration.isPressed ? AppTheme.blue.opacity(0.10) : AppTheme.blue.opacity(0.06))
            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .stroke(AppTheme.blue.opacity(0.18), lineWidth: 1)
            }
    }
}

struct PlainIconButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(AppTheme.ink)
            .frame(width: 44, height: 44)
            .background(configuration.isPressed ? AppTheme.line : AppTheme.surface)
            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .stroke(AppTheme.line, lineWidth: 1)
            }
    }
}
