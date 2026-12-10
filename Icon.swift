// Standalone icon renderer, run at build time on the Mac.
import Foundation
import CoreGraphics
import ImageIO

let rgb = CGColorSpace(name: CGColorSpace.sRGB)!
func ink(_ n: Int, _ a: CGFloat = 1) -> CGColor {
    let v = [CGFloat((n >> 16) & 255)/255, CGFloat((n >> 8) & 255)/255, CGFloat(n & 255)/255, a]
    return CGColor(colorSpace: rgb, components: v)!
}
func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> CGPath {
    CGPath(roundedRect: CGRect(x: x, y: y, width: w, height: h),
           cornerWidth: r, cornerHeight: r, transform: nil)
}
func render(_ px: Int, _ output: URL) {
    let c = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: px*4,
                      space: rgb, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let s = CGFloat(px) / 1024
    c.translateBy(x: 0, y: CGFloat(px))
    c.scaleBy(x: s, y: -s)
    func fill(_ path: CGPath, _ color: CGColor) {
        c.addPath(path); c.setFillColor(color); c.fillPath()
    }
    func edge(_ path: CGPath, _ color: CGColor, _ thickness: CGFloat = 2) {
        c.addPath(path); c.setStrokeColor(color); c.setLineWidth(thickness); c.strokePath()
    }
    func shade(_ path: CGPath, _ a: Int, _ b: Int) {
        let area = path.boundingBoxOfPath
        let gradient = CGGradient(colorsSpace: rgb, colors: [ink(a), ink(b)] as CFArray, locations: nil)!
        c.saveGState()
        c.addPath(path); c.clip()
        c.drawLinearGradient(gradient, start: CGPoint(x: area.midX, y: area.minY),
                             end: CGPoint(x: area.midX, y: area.maxY), options: [])
        c.restoreGState()
    }
    func shadow(_ path: CGPath, _ drop: CGFloat, _ blur: CGFloat) {
        c.saveGState()
        c.setShadow(offset: CGSize(width: 0, height: -drop*s), blur: blur*s, color: ink(0x06080f, 0.42))
        fill(path, ink(0x12141d))
        c.restoreGState()
    }

    let tile = box(100, 100, 824, 824, 182)
    shadow(tile, 13, 27)
    shade(tile, 0x363943, 0x13141b)
    edge(tile, ink(0xffffff, 0.23), 3)
    let sd = CGMutablePath()
    sd.move(to: CGPoint(x: 315, y: 193))
    sd.addLine(to: CGPoint(x: 604, y: 193))
    sd.addQuadCurve(to: CGPoint(x: 631, y: 204), control: CGPoint(x: 620, y: 193))
    sd.addLine(to: CGPoint(x: 748, y: 321))
    sd.addQuadCurve(to: CGPoint(x: 760, y: 351), control: CGPoint(x: 760, y: 333))
    sd.addLine(to: CGPoint(x: 760, y: 773))
    sd.addQuadCurve(to: CGPoint(x: 711, y: 822), control: CGPoint(x: 760, y: 822))
    sd.addLine(to: CGPoint(x: 313, y: 822))
    sd.addQuadCurve(to: CGPoint(x: 264, y: 773), control: CGPoint(x: 264, y: 822))
    sd.addLine(to: CGPoint(x: 264, y: 244))
    sd.addQuadCurve(to: CGPoint(x: 315, y: 193), control: CGPoint(x: 264, y: 193))
    sd.closeSubpath()
    shadow(sd, 15, 26)
    shade(sd, 0xfcfcff, 0xb3bacb)
    edge(sd, ink(0xffffff, 0.6))
    for j in 0..<5 {
        let x = 307 + CGFloat(j)*64
        let h: CGFloat = (j == 1 || j == 3) ? 104 : 91
        fill(box(x, 227, 46, 118, 9), ink(0x282936))
        shade(box(x+6, 235, 34, h, 5), 0xf2ab50, 0xffe5a6)
    }
    let panel = box(303, 385, 418, 391, 29)
    shade(panel, 0x151924, 0x2c3341)
    edge(panel, ink(0x070a12), 4)
    c.saveGState(); c.addPath(panel); c.clip()
    let colors = [0xf22f85, 0xff6553, 0xffcb46, 0x42d9a1, 0x37bded, 0x8e72ff]
    for (j,color) in colors.enumerated() {
        fill(box(302 + CGFloat(j)*70, 692, 71, 88, 0), ink(color))
    }
    c.restoreGState()
    c.setLineWidth(43); c.setLineJoin(.round); c.setLineCap(.round)
    c.setStrokeColor(ink(0xf5f7fc))
    c.move(to: CGPoint(x: 512, y: 456)); c.addLine(to: CGPoint(x: 512, y: 608)); c.strokePath()
    c.move(to: CGPoint(x: 424, y: 539)); c.addLine(to: CGPoint(x: 512, y: 624))
    c.addLine(to: CGPoint(x: 600, y: 539)); c.strokePath()
    let dest = CGImageDestinationCreateWithURL(output as CFURL, "public.png" as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, c.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(dest), "Cannot save the application icon.")
}

let dir = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
for size in [16,32,128,256,512] {
    for factor in [1,2] {
        let suffix = factor == 1 ? "" : "@2x"
        let file = "icon_\(size)x\(size)\(suffix).png"
        render(size * factor, dir.appendingPathComponent(file))
    }
}
