import Foundation
import Vision
import AppKit

// 이미지 한 장을 OCR해서 "midY<TAB>minX<TAB>maxX<TAB>높이<TAB>텍스트" 줄로 출력.
let path = CommandLine.arguments[1]
guard let img = NSImage(contentsOfFile: path),
      let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { exit(1) }
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = true
req.recognitionLanguages = ["ko-KR", "zh-Hant"]
try VNImageRequestHandler(cgImage: cg).perform([req])
let results: [VNRecognizedTextObservation] = req.results ?? []
for o in results {
    if let c = o.topCandidates(1).first {
        let b = o.boundingBox
        print("\(b.midY)\t\(b.minX)\t\(b.maxX)\t\(b.height)\t\(c.string)")
    }
}
