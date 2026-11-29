// Draws the TV app's art: the Courtside ball on a dark field, as the home-screen banner (640x360, xhdpi 320x180dp)
// and the icon (192px). swift make_art.swift res/drawable-xhdpi
import AppKit

let dark = NSColor(red: 0.08, green: 0.08, blue: 0.09, alpha: 1)
let orange = NSColor(red: 1.0, green: 0.54, blue: 0.24, alpha: 1)

func ball(in rect: NSRect) {
    orange.setFill()
    NSBezierPath(ovalIn: rect).fill()
    let line = rect.width * 0.042
    let c = CGPoint(x: rect.midX, y: rect.midY)
    dark.setStroke()
    let seams = NSBezierPath()
    seams.lineWidth = line
    seams.move(to: CGPoint(x: c.x, y: rect.minY)); seams.line(to: CGPoint(x: c.x, y: rect.maxY))
    seams.move(to: CGPoint(x: rect.minX, y: c.y)); seams.line(to: CGPoint(x: rect.maxX, y: c.y))
    seams.stroke()
    NSGraphicsContext.saveGraphicsState()
    NSBezierPath(ovalIn: rect).addClip()
    for side in [-1.0, 1.0] {
        let arc = NSBezierPath()
        arc.lineWidth = line
        arc.appendArc(withCenter: CGPoint(x: c.x + CGFloat(side) * rect.width * 0.83, y: c.y), radius: rect.width * 0.58, startAngle: 0, endAngle: 360)
        arc.stroke()
    }
    NSGraphicsContext.restoreGraphicsState()
}

func png(width: Int, height: Int, to path: String, draw: (NSRect) -> Void) {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                               bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    draw(NSRect(x: 0, y: 0, width: width, height: height))
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
}

let out = CommandLine.arguments[1]
png(width: 640, height: 360, to: "\(out)/banner.png") { frame in
    dark.setFill(); frame.fill()
    ball(in: NSRect(x: 52, y: 100, width: 160, height: 160))
    let title = NSAttributedString(string: "Courtside", attributes: [
        .font: NSFont.systemFont(ofSize: 76, weight: .semibold), .foregroundColor: NSColor.white, .kern: -1.5])
    title.draw(at: NSPoint(x: 240, y: 132))
}
png(width: 192, height: 192, to: "\(out)/icon.png") { frame in
    dark.setFill(); NSBezierPath(roundedRect: frame, xRadius: 40, yRadius: 40).fill()
    ball(in: frame.insetBy(dx: 34, dy: 34))
}
