// Render the launch scene as a 1024px macOS icon. Usage: swift make_icon.swift out.png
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

// Folded C, in the same centered coordinates as the splash SVG.
g.scaleBy(x: 1, y: -1)
func facet(_ hex: Int, _ points: [(Int, Int)]) {
    g.addLines(between: points.map { CGPoint(x: $0.0, y: $0.1) })
    g.closePath()
    g.setFillColor(color(hex))
    g.fillPath()
}
facet(0xb93e18, [(-236,-146), (-90,-64), (-90,64), (-236,146)])
facet(0xff692c, [(-236,146), (14,288), (264,146), (118,63), (14,122), (-90,63)])
facet(0xff9952, [(-236,-146), (14,-288), (264,-146), (118,-63), (14,-122), (-90,-63)])
context.flushGraphics()
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
