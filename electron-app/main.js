// B-Chat1493 desktop shell. Loads the live site in a native window.
// First launch shows a small setup: where to save received files, and launch-at-login.
// Set BCHAT_URL at build/run time (or edit SITE_URL) to point at your real deployment.
const { app, BrowserWindow, dialog, Menu, Notification, session, shell } = require("electron");
const fs = require("fs");
const path = require("path");

const SITE_URL = process.env.BCHAT_URL || "https://bchat1493.onrender.com";
const CONFIG_PATH = path.join(app.getPath("userData"), "bchat-config.json");

function loadConfig() { try { return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf8")); } catch (e) { return null; } }
function saveConfig(c) { try { fs.mkdirSync(path.dirname(CONFIG_PATH), { recursive: true }); fs.writeFileSync(CONFIG_PATH, JSON.stringify(c, null, 2)); } catch (e) {} }

async function firstRunSetup() {
  const cfg = { downloadDir: app.getPath("downloads"), launchAtLogin: false, setupDone: true };
  await dialog.showMessageBox({ type: "info", title: "Welcome to B-Chat1493", message: "Quick setup",
    detail: "Next you can choose a folder for files other people send you. Chats stay end-to-end through the site's encrypted servers.", buttons: ["Continue"] });
  const pick = await dialog.showOpenDialog({ title: "Where should received files be saved?", defaultPath: cfg.downloadDir, properties: ["openDirectory", "createDirectory"] });
  if (!pick.canceled && pick.filePaths[0]) cfg.downloadDir = pick.filePaths[0];
  const login = await dialog.showMessageBox({ type: "question", title: "Start with your computer?", message: "Launch B-Chat1493 when you sign in?", buttons: ["Yes", "No"], defaultId: 1 });
  cfg.launchAtLogin = login.response === 0;
  saveConfig(cfg);
  return cfg;
}

async function createWindow() {
  let cfg = loadConfig();
  if (!cfg || !cfg.setupDone) cfg = await firstRunSetup();
  app.setLoginItemSettings({ openAtLogin: !!cfg.launchAtLogin });

  session.defaultSession.on("will-download", (e, item) => { item.setSavePath(path.join(cfg.downloadDir, item.getFilename())); });
  session.defaultSession.setPermissionRequestHandler((wc, permission, cb) => cb(["media", "notifications", "fullscreen", "clipboard-read"].includes(permission)));

  const win = new BrowserWindow({ width: 1280, height: 820, title: "B-Chat1493", icon: path.join(__dirname, "build", "icon.png"),
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true } });
  Menu.setApplicationMenu(null);
  win.webContents.setWindowOpenHandler(({ url }) => { if (!url.startsWith(SITE_URL)) { shell.openExternal(url); return { action: "deny" }; } return { action: "allow" }; });
  win.loadURL(SITE_URL);
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) app.quit();
else app.whenReady().then(() => { createWindow(); app.on("activate", () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); }); });
app.on("window-all-closed", () => { if (process.platform !== "darwin") app.quit(); });
