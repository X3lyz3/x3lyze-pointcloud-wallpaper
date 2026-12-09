' X3LYZE Point-Cloud Console — Universal Silent Windows Telemetry Launcher
' Automatically finds Python (pyw / pythonw) on ANY Windows PC without hardcoded usernames.

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)

scriptPath = dir & "\telemetry_bridge.py"
If Not fso.FileExists(scriptPath) Then
    scriptPath = dir & "\telemetry_bridge.pyw"
End If
If Not fso.FileExists(scriptPath) Then
    MsgBox "telemetry_bridge.py not found in: " & dir, vbExclamation, "X3LYZE Telemetry"
    WScript.Quit 1
End If

Function FindPythonW()
    Dim localApp, pyRoot, subF, cand
    ' 1. Try Windows Python Launcher (pyw.exe) or pythonw.exe in PATH
    On Error Resume Next
    If sh.Run("cmd /c where pyw.exe >nul 2>&1", 0, True) = 0 Then
        FindPythonW = "pyw.exe"
        Exit Function
    End If
    If sh.Run("cmd /c where pythonw.exe >nul 2>&1", 0, True) = 0 Then
        FindPythonW = "pythonw.exe"
        Exit Function
    End If
    On Error GoTo 0

    ' 2. Search %LOCALAPPDATA%\Programs\Python\Python3*\pythonw.exe
    localApp = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%")
    pyRoot = localApp & "\Programs\Python"
    If fso.FolderExists(pyRoot) Then
        For Each subF In fso.GetFolder(pyRoot).SubFolders
            cand = subF.Path & "\pythonw.exe"
            If fso.FileExists(cand) Then
                FindPythonW = cand
                Exit Function
            End If
        Next
    End If

    ' 3. Search C:\Python3*\pythonw.exe
    If fso.FolderExists("C:\") Then
        For Each subF In fso.GetFolder("C:\").SubFolders
            If LCase(Left(subF.Name, 6)) = "python" Then
                cand = subF.Path & "\pythonw.exe"
                If fso.FileExists(cand) Then
                    FindPythonW = cand
                    Exit Function
                End If
            End If
        Next
    End If

    FindPythonW = ""
End Function

pyExe = FindPythonW()
If pyExe = "" Then
    MsgBox "Python 3 not found! Please install Python 3 from https://www.python.org/downloads/ (check 'Add Python to PATH') and run again.", vbCritical, "X3LYZE Telemetry"
    WScript.Quit 1
End If

sh.Run """" & pyExe & """ """ & scriptPath & """", 0, False
