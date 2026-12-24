// Render the scoreboard C as a 1024px macOS icon (tv/make_art.swift draws the same mark for the TV and phone). Usage: swift make_icon.swift out.png
import AppKit

let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1024, pixelsHigh: 1024,
    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
    colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
let context = NSGraphicsContext(bitmapImageRep: bitmap)!
NSGraphicsContext.current = context
let g = context.cgContext
g.translateBy(x: 512, y: 512)

func color(_ hex: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(red: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: alpha)
}
func disc(_ radius: CGFloat, at p: CGPoint = .zero) -> CGRect {
    CGRect(x: p.x-radius, y: p.y-radius, width: 2*radius, height: 2*radius)
}
let tile = CGPath(roundedRect: disc(412), cornerWidth: 185, cornerHeight: 185, transform: nil)
g.addPath(tile)
g.clip()
let graphite = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
    colors: [color(0x26282e), color(0x0c0d10)] as CFArray, locations: [0,1])!
g.drawLinearGradient(graphite, start: CGPoint(x: 0,y: 412), end: CGPoint(x: 0,y: -412), options: [])
g.addPath(tile)
g.setStrokeColor(color(0xffffff, 0.15))
g.setLineWidth(5)
g.strokePath()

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
mark(g, center: .zero, height: 500)
context.flushGraphics()
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
