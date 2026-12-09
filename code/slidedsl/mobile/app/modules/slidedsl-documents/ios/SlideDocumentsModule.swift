import ExpoModulesCore
import Foundation
import PDFKit

// Versão iOS do módulo de documentos. Mesmas funções e mensagens do
// SlideDocumentsModule.kt; o PDF é lido com PDFKit em vez de PDFBox.
// Compartilhar um arquivo de outro app para o SlideDSL (share sheet) não
// existe no iOS sem uma Share Extension: takePendingDocument devolve nil.
public class SlideDocumentsModule: Module {
  private let maxBytes: Int64 = 10 * 1024 * 1024
  private let maxChars = 200_000
  private let suffixes = ["pdf", "docx", "txt", "md", "csv"]
  private let mimes = [
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain", "text/markdown", "text/x-markdown", "text/csv", "text/comma-separated-values",
  ]

  public func definition() -> ModuleDefinition {
    Name("SlideDocuments")
    Events("onDocument")

    AsyncFunction("takePendingDocument") { () -> [String: Any]? in
      return nil
    }

    AsyncFunction("importDocument") { (uri: String, name: String, mime: String) -> [String: Any] in
      return try self.copyDocument(uri, name, mime)
    }

    AsyncFunction("deleteDocument") { (uri: String) in
      try? FileManager.default.removeItem(at: try self.localFile(uri))
    }

    AsyncFunction("extractPdf") { (uri: String) -> [String: Any] in
      let file = try self.localFile(uri)
      let size = (try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
      guard Int64(size) <= self.maxBytes else { throw DocError("O documento deve ter no máximo 10 MB.") }
      guard let document = PDFDocument(url: file) else {
        throw DocError("Não foi possível ler o PDF. Ele pode estar corrompido ou protegido por senha.")
      }
      if document.isLocked || (document.isEncrypted && !document.allowsCopying) {
        throw DocError("PDF protegido contra extração de texto.")
      }
      var parts: [[String: Any]] = []
      var chars = 0
      for index in 0..<document.pageCount {
        let text = document.page(at: index)?.string ?? ""
        chars += text.count
        guard chars <= self.maxChars else { throw DocError("O documento excede 200 mil caracteres extraídos.") }
        parts.append(["page": index + 1, "text": text])
      }
      guard parts.contains(where: { !(($0["text"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) else {
        throw DocError("PDF sem texto selecionável")
      }
      return ["pages": document.pageCount, "parts": parts]
    }
  }

  private func root() throws -> URL {
    let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
    let dir = caches.appendingPathComponent("slidedsl-documents", isDirectory: true)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    return dir
  }

  private func localFile(_ uri: String) throws -> URL {
    guard let url = URL(string: uri), url.isFileURL else { throw DocError("URI de documento local inválida.") }
    let file = url.standardizedFileURL.resolvingSymlinksInPath()
    let dir = try root().standardizedFileURL.resolvingSymlinksInPath()
    guard file.deletingLastPathComponent().path == dir.path else { throw DocError("Documento fora do cache privado.") }
    return file
  }

  private func copyDocument(_ value: String, _ suggestedName: String, _ suggestedMime: String) throws -> [String: Any] {
    guard let source = URL(string: value), source.isFileURL else {
      throw DocError("Escolha um arquivo local ou de um provedor de documentos.")
    }
    let scoped = source.startAccessingSecurityScopedResource()
    defer { if scoped { source.stopAccessingSecurityScopedResource() } }

    var name = suggestedName.isEmpty ? source.lastPathComponent : suggestedName
    if name.isEmpty { name = "documento" }
    name = String(name.replacingOccurrences(of: "\\", with: "/").split(separator: "/").last ?? "documento").prefix(180).description
    let suffix = (name as NSString).pathExtension.lowercased()
    guard suffixes.contains(suffix) || mimes.contains(suggestedMime) else {
      throw DocError("Formato não suportado. Escolha PDF, DOCX, TXT, MD ou CSV.")
    }
    let size = (try? source.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
    guard Int64(size) <= maxBytes else { throw DocError("O documento deve ter no máximo 10 MB.") }

    let out = try root().appendingPathComponent(UUID().uuidString)
    do {
      let data = try Data(contentsOf: source)
      guard Int64(data.count) <= maxBytes else { throw DocError("O documento deve ter no máximo 10 MB.") }
      try data.write(to: out)
      return ["uri": out.absoluteString, "name": name, "bytes": data.count, "mime": suggestedMime]
    } catch {
      try? FileManager.default.removeItem(at: out)
      throw error
    }
  }
}

struct DocError: Error, CustomStringConvertible, LocalizedError {
  let message: String
  init(_ message: String) { self.message = message }
  var description: String { message }
  var errorDescription: String? { message }
}
