Pod::Spec.new do |s|
  s.name           = 'SlideDocuments'
  s.version        = '0.3.0'
  s.summary        = 'Leitura local de documentos do SlideDSL (PDFKit).'
  s.author         = 'SlideDSL'
  s.homepage       = 'https://github.com/Thiago-Brito/AI4good'
  s.license        = 'MIT'
  s.platforms      = { :ios => '15.1' }
  s.source         = { git: '' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.frameworks     = 'PDFKit'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES', 'SWIFT_COMPILATION_MODE' => 'wholemodule' }
  s.source_files   = '**/*.{h,m,swift}'
end
