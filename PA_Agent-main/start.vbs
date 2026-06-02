' PA Agent - Silent Launcher for Windows
' Double-click to start without any console window

Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonPath = fso.BuildPath(scriptDir, ".venv\Scripts\pythonw.exe")
runPyPath = fso.BuildPath(scriptDir, "run.py")

' Validate paths
If Not fso.FileExists(pythonPath) Then
    WScript.Echo "Virtual environment not found:" & vbCrLf & pythonPath & vbCrLf & vbCrLf & "Please run: python -m venv .venv"
    WScript.Quit 1
End If

If Not fso.FileExists(runPyPath) Then
    WScript.Echo "run.py not found in:" & vbCrLf & scriptDir
    WScript.Quit 1
End If

' Launch silently (windowStyle=0 = hidden)
WshShell.Run Chr(34) & pythonPath & Chr(34) & " " & Chr(34) & runPyPath & Chr(34), 0, False