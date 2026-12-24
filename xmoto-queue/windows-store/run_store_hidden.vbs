' 登入 Windows 時用隱藏視窗執行 run_store.bat。刪除開機資料夾裡的捷徑／這個檔案即可停止自動執行。
Set sh = CreateObject("WScript.Shell")
sh.Run "cmd /c ""C:\xmoto-queue\windows-store\run_store.bat""", 0, False
