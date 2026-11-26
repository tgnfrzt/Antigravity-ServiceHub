Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = baseDir
WshShell.Run "pythonw.exe """ & baseDir & "\hub_main.pyw""", 0, False
Set WshShell = Nothing
Set fso = Nothing
