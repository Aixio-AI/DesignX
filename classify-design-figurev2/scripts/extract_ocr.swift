#!/usr/bin/env swift

import Foundation
import Vision

func jsonLine(_ payload: [String: Any]) {
    guard let data = try? JSONSerialization.data(withJSONObject: payload),
          let line = String(data: data, encoding: .utf8) else { return }
    print(line)
}

var arguments = Array(CommandLine.arguments.dropFirst())
var topFraction: Double? = nil
if arguments.count >= 2, arguments[0] == "--top-fraction" {
    guard let value = Double(arguments[1]), value > 0, value <= 1 else {
        fputs("ERROR: --top-fraction must be greater than 0 and at most 1\n", stderr)
        exit(2)
    }
    topFraction = value
    arguments.removeFirst(2)
}

if arguments == ["--stdin"] {
    arguments = []
    while let line = readLine() {
        let value = line.trimmingCharacters(in: .whitespacesAndNewlines)
        if !value.isEmpty { arguments.append(value) }
    }
}

for argument in arguments {
    let url = URL(fileURLWithPath: argument)
    guard FileManager.default.fileExists(atPath: argument) else {
        jsonLine(["path": argument, "error": "cannot_open_image"])
        continue
    }

    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    if let fraction = topFraction {
        request.regionOfInterest = CGRect(x: 0, y: 1 - fraction, width: 1, height: fraction)
    }

    do {
        try VNImageRequestHandler(url: url, options: [:]).perform([request])
        let observations = (request.results ?? []).sorted { left, right in
            let verticalDelta = left.boundingBox.maxY - right.boundingBox.maxY
            if abs(verticalDelta) > 0.02 { return verticalDelta > 0 }
            return left.boundingBox.minX < right.boundingBox.minX
        }
        let lines = observations.compactMap { $0.topCandidates(1).first?.string }
        jsonLine(["path": argument, "text": lines.joined(separator: " ")])
    } catch {
        jsonLine(["path": argument, "error": String(describing: error)])
    }
}
