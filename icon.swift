// Draws the Talkback icon: the buddy at night, over the harbour. Usage: icon OUTPUT.png
import Cocoa
let size = 1024.0
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1024, pixelsHigh: 1024, bitsPerSample: 8, samplesPerPixel: 4,
                           hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
func colour(_ hex: Int) -> NSColor {
    NSColor(red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255, alpha: 1)
}
let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 186, yRadius: 186)
tile.addClip()
NSGradient(starting: colour(0x2B3F9E), ending: colour(0x6CC5F7))!.draw(in: NSRect(x: 100, y: 100, width: 824, height: 824), angle: 270)
func wave(_ y: Double, _ hex: Int, _ shift: Double) {
    let p = NSBezierPath()
    p.move(to: NSPoint(x: 0, y: 0)); p.line(to: NSPoint(x: 0, y: y))
    var x = -shift
    while x < size + 200 {
        p.curve(to: NSPoint(x: x + 170, y: y), controlPoint1: NSPoint(x: x + 55, y: y + 50), controlPoint2: NSPoint(x: x + 115, y: y + 50)); x += 170
    }
    p.line(to: NSPoint(x: size + 200, y: 0)); p.close(); colour(hex).setFill(); p.fill()
}
wave(270, 0x2D93C8, 60)
let bubble = NSBezierPath(roundedRect: NSRect(x: 252, y: 340, width: 520, height: 420), xRadius: 132, yRadius: 132)
colour(0xFFC93C).setFill(); bubble.fill()
let tail = NSBezierPath(); tail.move(to: NSPoint(x: 350, y: 400)); tail.line(to: NSPoint(x: 350, y: 222)); tail.line(to: NSPoint(x: 520, y: 360)); tail.close(); tail.fill()
colour(0x17245C).setFill()
for x in [408.0, 616.0] { NSBezierPath(ovalIn: NSRect(x: x - 34, y: 556, width: 68, height: 84)).fill() }
let mouth = NSBezierPath(); mouth.move(to: NSPoint(x: 414, y: 508)); mouth.curve(to: NSPoint(x: 610, y: 508), controlPoint1: NSPoint(x: 450, y: 396), controlPoint2: NSPoint(x: 574, y: 396)); mouth.close(); mouth.fill()
wave(190, 0x1A6A9E, 130)
NSGraphicsContext.current?.flushGraphics()
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
