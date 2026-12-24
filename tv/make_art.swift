// Draws Courtside's art for the TV and phone apps, with the same folded C and graphite as the Mac's icon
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

/// The folded C, ``height`` tall, centered on ``center`` (the splash's coordinates: 576 units tall, y down).
func mark(_ g: CGContext, center: CGPoint, height: CGFloat) {
    g.saveGState()
    g.translateBy(x: center.x, y: center.y)
    g.scaleBy(x: height / 576, y: -height / 576)
    func facet(_ hex: Int, _ points: [(Int, Int)]) {
        g.addLines(between: points.map { CGPoint(x: $0.0 - 14, y: $0.1) })
        g.closePath()
        g.setFillColor(color(hex))
        g.fillPath()
    }
    facet(0xb93e18, [(-236, -146), (-90, -64), (-90, 64), (-236, 146)])
    facet(0xff692c, [(-236, 146), (14, 288), (264, 146), (118, 63), (14, 122), (-90, 63)])
    facet(0xff9952, [(-236, -146), (14, -288), (264, -146), (118, -63), (14, -122), (-90, -63)])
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
    mark(g, center: CGPoint(x: 134, y: 180), height: 168)
    let title = NSAttributedString(string: "Courtside", attributes: [
        .font: NSFont.systemFont(ofSize: 76, weight: .semibold), .foregroundColor: NSColor.white, .kern: -2.5])
    title.draw(at: NSPoint(x: 238, y: 180 - title.size().height / 2))
}
png(width: 192, height: 192, to: "\(tv)/icon.png") { g, frame in
    g.addPath(CGPath(roundedRect: frame, cornerWidth: 40, cornerHeight: 40, transform: nil))
    g.clip()
    field(g, frame)
    mark(g, center: CGPoint(x: 96, y: 96), height: 128)
}
if CommandLine.arguments.count > 2 {
    for size in [180, 192, 512] {
        png(width: size, height: size, to: "\(CommandLine.arguments[2])/icon-\(size).png") { g, frame in
            field(g, frame)
            mark(g, center: CGPoint(x: frame.midX, y: frame.midY), height: CGFloat(size) * 0.62)
        }
    }
}
