// Draws Courtside's art for the TV and phone apps, with the same scoreboard C and graphite as the Mac's icon
// (desktop/make_icon.swift): the TV's home-screen banner (640x360, xhdpi 320x180dp) and icon (192px), and the phone's
// home-screen icons, which fill the square because the phone rounds the corners itself.
// swift make_art.swift res/drawable-xhdpi ../frontend/public/icons
import AppKit

func color(_ hex: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(red: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: alpha)
}

func field(_ g: CGContext, _ rect: CGRect) {
    let graphite = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
                              colors: [color(0x26282e), color(0x0c0d10)] as CFArray, locations: [0, 1])!
    g.drawLinearGradient(graphite, start: CGPoint(x: 0, y: rect.maxY), end: CGPoint(x: 0, y: rect.minY), options: [])
}

/// The scoreboard C, ``height`` tall, centered on ``center``: a seven-segment digit leaning like the app's display type,
/// with the C's four segments lit and the other three switched off.
func mark(_ g: CGContext, center: CGPoint, height: CGFloat) {
    g.saveGState()
    g.translateBy(x: center.x, y: center.y)
    g.scaleBy(x: height / 77, y: height / 77)
    g.concatenate(CGAffineTransform(a: 1, b: 0, c: tan(10 * .pi / 180), d: 1, tx: 0, ty: 0))
    func segment(from a: CGPoint, to b: CGPoint, lit: Bool) {
        let t: CGFloat = 5.5, across = a.y == b.y
        let points = across
            ? [a, CGPoint(x: a.x + t, y: a.y + t), CGPoint(x: b.x - t, y: b.y + t), b, CGPoint(x: b.x - t, y: b.y - t), CGPoint(x: a.x + t, y: a.y - t)]
            : [a, CGPoint(x: a.x + t, y: a.y + t), CGPoint(x: b.x + t, y: b.y - t), b, CGPoint(x: b.x - t, y: b.y - t), CGPoint(x: a.x - t, y: a.y + t)]
        g.addLines(between: points)
        g.closePath()
        g.setFillColor(lit ? color(0xff6a2b) : color(0xffffff, 0.13))
        g.fillPath()
    }
    for (y, lit) in [(33, true), (0, false), (-33, true)] as [(CGFloat, Bool)] {
        segment(from: CGPoint(x: -19.5, y: y), to: CGPoint(x: 19.5, y: y), lit: lit)
    }
    for (x, lit) in [(-21, true), (21, false)] as [(CGFloat, Bool)] {
        segment(from: CGPoint(x: x, y: 1.5), to: CGPoint(x: x, y: 31.5), lit: lit)
        segment(from: CGPoint(x: x, y: -31.5), to: CGPoint(x: x, y: -1.5), lit: lit)
    }
    g.restoreGState()
}

func png(width: Int, height: Int, to path: String, draw: (CGContext, CGRect) -> Void) {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                               bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    let context = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.current = context
    draw(context.cgContext, CGRect(x: 0, y: 0, width: width, height: height))
    context.flushGraphics()
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
}

let tv = CommandLine.arguments[1]
png(width: 640, height: 360, to: "\(tv)/banner.png") { g, frame in
    field(g, frame)
    mark(g, center: CGPoint(x: 134, y: 180), height: 164)
    let title = NSAttributedString(string: "Courtside", attributes: [
        .font: NSFont.systemFont(ofSize: 76, weight: .semibold), .foregroundColor: NSColor.white, .kern: -2.5])
    title.draw(at: NSPoint(x: 238, y: 180 - title.size().height / 2))
}
png(width: 192, height: 192, to: "\(tv)/icon.png") { g, frame in
    g.addPath(CGPath(roundedRect: frame, cornerWidth: 40, cornerHeight: 40, transform: nil))
    g.clip()
    field(g, frame)
    mark(g, center: CGPoint(x: 96, y: 96), height: 122)
}
if CommandLine.arguments.count > 2 {
    for size in [180, 192, 512] {
        png(width: size, height: size, to: "\(CommandLine.arguments[2])/icon-\(size).png") { g, frame in
            field(g, frame)
            mark(g, center: CGPoint(x: frame.midX, y: frame.midY), height: CGFloat(size) * 0.6)
        }
    }
}
