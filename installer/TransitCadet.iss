; مُثبِّت Transit Cadet (Inno Setup 6) | Inno Setup installer script
; تثبيت per-user إلى %LOCALAPPDATA% (بلا UAC، أودَع مع SmartScreen).
; بيانات الوكالة في ...\TransitCadet\data خارج {app} فلا تمسّها إعادة/إلغاء التثبيت.
; البناء: ISCC.exe installer\TransitCadet.iss  →  Output\TransitCadet-Setup-*.exe

#define AppName        "Transit Cadet"
#define AppVersion     "0.1.0"
#define AppPublisher   "Transit Cadet"
#define AppExe         "TransitCadet.exe"

[Setup]
AppId={{8E2A6C1F-2D5B-4C9A-9E13-A1B2C3D4E5F6}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\TransitCadet\app
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=TransitCadet-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; أزِل التعليق بعد إضافة الأيقونة:  SetupIconFile=installer\transit_cadet.ico
; أزِل التعليق بعد تسجيل أداة التوقيع (القسم 6):  SignTool=signtool

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Files]
; ناتج PyInstaller --onedir بأكمله
Source: "..\dist\TransitCadet\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Transit Cadet"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\Transit Cadet";  Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; Flags: unchecked

[Run]
Filename: "{app}\{#AppExe}"; Description: "تشغيل Transit Cadet"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; نحذف ملفّات البرنامج فقط؛ بيانات الوكالة في {localappdata}\TransitCadet\data تبقى
Type: filesandordirs; Name: "{app}"
