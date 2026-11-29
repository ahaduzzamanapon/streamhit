!define APP_NAME "NXLY Stream"
!define APP_EXE "NXLY Stream.exe"
!define APP_VERSION "1.0.36"

Name "${APP_NAME}"
OutFile "dist\NXLY-Stream-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\NXLY Stream"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32

Icon "..\desktop\assets\icon.ico"
UninstallIcon "..\desktop\assets\icon.ico"

Page directory
Page instfiles

Section "Install"
  SetOutPath "$INSTDIR"
  File "bin\NXLY Stream.exe"
  File "bin\libmpv-2.dll"
  File "..\desktop\assets\icon.ico"

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\icon.ico"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\icon.ico"

  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\NXLYStream" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\NXLYStream" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\NXLYStream" "Publisher" "NXLY Stream"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\NXLYStream" "UninstallString" "$\"$INSTDIR\Uninstall.exe$\""
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\NXLYStream" "DisplayIcon" "$INSTDIR\icon.ico"

  Exec '"$INSTDIR\${APP_EXE}"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  Delete "$INSTDIR\NXLY Stream.exe"
  Delete "$INSTDIR\libmpv-2.dll"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\NXLYStream"
SectionEnd

