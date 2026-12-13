// Native Studio V2/V3 app icons. Original MiSTer SVG replaces the SD contacts.
// Build-time only; no runtime dependency or change to the engines.
import Foundation
import AppKit
import CoreText
import CoreGraphics
import ImageIO

let args = CommandLine.arguments
precondition(args.count == 4 && ["V2", "V3"].contains(args[2]),
             "Usage: VersionIcon output.iconset V2|V3 MiSTer.svg")
let version = args[2]
let logoURL = URL(fileURLWithPath: args[3])
guard let logo = NSImage(contentsOf: logoURL) else { fatalError("Original MiSTer logo missing") }
var logoBounds = CGRect(origin: .zero, size: logo.size)
guard let logoBitmap = logo.cgImage(forProposedRect: &logoBounds, context: nil, hints: nil)
else { fatalError("Cannot render original MiSTer SVG") }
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
    // The card's clipped upper-right corner is kept clear. Use the real
    // SVG's aspect ratio and original artwork, not a redrawn wordmark.
    let logoWidth: CGFloat = px <= 32 ? 348 : 350
    let logoHeight = logoWidth * CGFloat(logoBitmap.height) / CGFloat(logoBitmap.width)
    let logoRect = CGRect(x: 306, y: 291 - logoHeight / 2,
                          width: logoWidth, height: logoHeight)
    c.saveGState()
    c.interpolationQuality = .high
    c.translateBy(x: logoRect.minX, y: logoRect.maxY)
    c.scaleBy(x: 1, y: -1)
    c.draw(logoBitmap, in: CGRect(origin: .zero, size: logoRect.size))
    c.restoreGState()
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
    // Distinguish V2 and V3 in Finder and the Dock. At the smallest
    // resolutions, keep the numeral large and retain the colour identity.
    let tiny = px <= 32
    let badgeRect = tiny ? CGRect(x:544,y:591,width:352,height:288)
                         : CGRect(x:550,y:683,width:326,height:194)
    let badge = box(badgeRect.minX,badgeRect.minY,badgeRect.width,badgeRect.height,
                    tiny ? 84:54)
    let light = version == "V2" ? 0xe94c8c : 0x23afa6
    let face = version == "V2" ? 0xb51b59 : 0x106d72
    let dark = version == "V2" ? 0x641338 : 0x0b424b
    c.saveGState()
    c.setShadow(offset: CGSize(width: 0, height: -10), blur: 16,
                color: ink(0x000000,0.65))
    fill(badge,ink(face))
    c.restoreGState()
    c.saveGState()
    c.addPath(badge); c.clip()
    let badgeGradient = CGGradient(colorsSpace:rgb,
        colors:[ink(light),ink(face),ink(dark)] as CFArray, locations:[0,0.48,1])!
    c.drawLinearGradient(badgeGradient,
                         start:CGPoint(x:badgeRect.midX,y:badgeRect.minY),
                         end:CGPoint(x:badgeRect.midX,y:badgeRect.maxY),options:[])
    c.restoreGState()
    edge(badge, ink(0xffffff,0.90), tiny ? 14:7)
    let label = tiny ? String(version.suffix(1)) : version
    let font = CTFontCreateWithName("HelveticaNeue-Bold" as CFString,tiny ? 236:154,nil)
    let attrs = [kCTFontAttributeName:font,kCTForegroundColorAttributeName:ink(0xffffff)] as CFDictionary
    let line = CTLineCreateWithAttributedString(CFAttributedStringCreate(nil,label as CFString,attrs)!)
    let bounds = CTLineGetBoundsWithOptions(line,.useGlyphPathBounds)
    c.saveGState()
    c.translateBy(x:badgeRect.midX,y:badgeRect.midY)
    c.scaleBy(x:1,y:-1)
    c.textMatrix = .identity
    c.textPosition = CGPoint(x:-bounds.midX,y:-bounds.midY)
    CTLineDraw(line,c)
    c.restoreGState()
    let dest = CGImageDestinationCreateWithURL(output as CFURL, "public.png" as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, c.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(dest), "Cannot save the application icon.")
}

let dir = URL(fileURLWithPath: args[1], isDirectory: true)
try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
for size in [16,32,128,256,512] {
    for factor in [1,2] {
        let suffix = factor == 1 ? "" : "@2x"
        let file = "icon_\(size)x\(size)\(suffix).png"
        render(size * factor, dir.appendingPathComponent(file))
    }
}
