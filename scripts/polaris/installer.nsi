Unicode True
RequestExecutionLevel user
Name "Nekko Polaris"
InstallDir "$LOCALAPPDATA\Programs\Nekko Polaris"
!cd "..\.."
OutFile "outputs\Nekko-Polaris-${VERSION}-Setup.exe"
SetCompressor zlib
ShowInstDetails show
Page instfiles
Section
  IfFileExists "$INSTDIR\Start-Polaris.cmd" ready
  IfFileExists "$INSTDIR\*.*" 0 ready
  Abort "Unexpected existing directory"
ready:
  SetOutPath "$INSTDIR"
  File "Start-Polaris.cmd"
  File "LICENSE"
  File "README.md"
  File "VERSION.txt"
  SetOutPath "$INSTDIR\docs"
  File "docs\aio-gpt.md"
  File "docs\aio-gpt.sha256"
  SetOutPath "$INSTDIR\scripts"
  File "scripts\check-aio.py"
  File "scripts\install-tinyasr.py"
  File "scripts\install-tiny-vanya.py"
  SetOutPath "$INSTDIR\runtime"
  File /r "runtime\*.*"
  SetOutPath "$INSTDIR"
  StrCpy $0 "$INSTDIR\runtime\NekkoAgent.exe"
  IfFileExists "$INSTDIR\Nekko.ico" 0 +2
  StrCpy $0 "$INSTDIR\Nekko.ico"
  CreateShortcut "$DESKTOP\Nekko Polaris.lnk" "$INSTDIR\Start-Polaris.cmd" "" "$0" 0
  CreateShortcut "$SMPROGRAMS\Nekko Polaris.lnk" "$INSTDIR\Start-Polaris.cmd" "" "$0" 0
  ExecShell "open" "$INSTDIR\Start-Polaris.cmd" "" SW_HIDE
SectionEnd
