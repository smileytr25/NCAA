// Draws the Courtside app icon (a basketball on a dark tile) as a 1024px PNG: swift make_icon.swift out.png
import AppKit

let size: CGFloat = 1024
let image = NSImage(size: NSSize(width: size, height: size))
image.lockFocus()
let tile = NSRect(x: 100, y: 100, width: 824, height: 824)
NSColor(red: 0.08, green: 0.08, blue: 0.09, alpha: 1).setFill()
NSBezierPath(roundedRect: tile, xRadius: 185, yRadius: 185).fill()

let ball = NSRect(x: 252, y: 252, width: 520, height: 520)
NSColor(red: 1.0, green: 0.54, blue: 0.24, alpha: 1).setFill()
NSBezierPath(ovalIn: ball).fill()

let seam = NSColor(red: 0.08, green: 0.08, blue: 0.09, alpha: 1)
seam.setStroke()
let c = CGPoint(x: 512, y: 512)
let lines = NSBezierPath()
lines.lineWidth = 22
lines.move(to: CGPoint(x: c.x, y: ball.minY)); lines.line(to: CGPoint(x: c.x, y: ball.maxY))
lines.move(to: CGPoint(x: ball.minX, y: c.y)); lines.line(to: CGPoint(x: ball.maxX, y: c.y))
lines.stroke()
NSGraphicsContext.saveGraphicsState()
NSBezierPath(ovalIn: ball).addClip()
for side in [-1.0, 1.0] {
    let arc = NSBezierPath()
    arc.lineWidth = 22
    let centerX = c.x + CGFloat(side) * 430
    arc.appendArc(withCenter: CGPoint(x: centerX, y: c.y), radius: 300, startAngle: 0, endAngle: 360)
    arc.stroke()
}
NSGraphicsContext.restoreGraphicsState()
image.unlockFocus()

let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
