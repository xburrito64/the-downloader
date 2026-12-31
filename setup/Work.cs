// What the setup does, without its looks (those are in Look.cs).
//
// It is compiled by the C# compiler that is part of Windows (see build.py), which knows C# 5 only:
// no $"text", no ?. and no expression bodies.
//
// Where things go:   %LOCALAPPDATA%\Programs\THE Downloader
//   src, ui, python, licences, pyproject.toml, installed.json    the app, exchanged as a whole by an update
//   tools                                                        ffmpeg and Deno, fetched from their makers
//   .engine                                                      the app's own newer engines (see engine.py), left alone
//   Uninstall.exe                                                this program without the app inside
// Settings, history and the Spotify login live elsewhere (see paths.py) and stay unless asked for. Music is never touched.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Threading;
using Microsoft.Win32;

namespace TheDownloader {

  // A problem with a sentence the user can read.
  public class Trouble : Exception { public Trouble(string text) : base(text) {} }
  public class Stopped : Exception {}

  public class Options {
    public string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", App.Name);
    public string Links = "";       // for trying it out: shortcuts go into this folder instead of the desktop and the Start menu
    public int UpdatePid;           // started by the app: wait until this process is gone, then begin without asking
    public bool Remove;
    public string Pictures = "";    // for trying it out: save what the window shows into this folder
    public bool Go;                 // for trying it out: press the buttons by itself
    public float Scale;             // for trying it out: as on a screen set to 150 %, for example

    public static Options Read(string[] args) {
      var o = new Options();
      for (int i = 0; i < args.Length; i++) {
        string next = i + 1 < args.Length ? args[i + 1] : "";
        switch (args[i].ToLowerInvariant()) {
          case "/folder": o.Folder = Path.GetFullPath(next); i++; break;
          case "/links": o.Links = Path.GetFullPath(next); i++; break;
          case "/update": int.TryParse(next, out o.UpdatePid); i++; break;
          case "/pictures": o.Pictures = Path.GetFullPath(next); i++; break;
          case "/scale": float.TryParse(next, NumberStyles.Float, CultureInfo.InvariantCulture, out o.Scale); i++; break;
          case "/remove": o.Remove = true; break;
          case "/go": o.Go = true; break;
        }
      }
      return o;
    }
  }

  public static class App {
    public const string Name = "THE Downloader";
    public const string Id = "xburrito64.THEDownloader";   // the same as in window.py
    public const string Page = "https://github.com/xburrito64/the-downloader";
    const string Entry = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\THEDownloader";

    public static Stream Resource(string name) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(name); }
    public static bool HasPayload { get { return Assembly.GetExecutingAssembly().GetManifestResourceNames().Contains("app.zip"); } }

    public static string Version {
      get { using (var reader = new StreamReader(Resource("version.txt"))) return reader.ReadToEnd().Trim(); }
    }

    // The entry in Windows' list of installed apps.
    public static void Register(Options o) {
      if (o.Links != "") return;
      using (var key = Registry.CurrentUser.CreateSubKey(Entry)) {
        string bye = Path.Combine(o.Folder, "Uninstall.exe");
        key.SetValue("DisplayName", Name);
        key.SetValue("DisplayVersion", Version);
        key.SetValue("DisplayIcon", bye);
        key.SetValue("Publisher", "xburrito64");
        key.SetValue("URLInfoAbout", Page);
        key.SetValue("InstallLocation", o.Folder);
        key.SetValue("UninstallString", "\"" + bye + "\"");
        key.SetValue("EstimatedSize", (int)(Size(o.Folder) / 1024), RegistryValueKind.DWord);
        key.SetValue("NoModify", 1, RegistryValueKind.DWord);
        key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
      }
    }

    public static void Unregister(Options o) {
      if (o.Links == "") Registry.CurrentUser.DeleteSubKeyTree(Entry, false);
    }

    static long Size(string folder) {
      return new DirectoryInfo(folder).EnumerateFiles("*", SearchOption.AllDirectories).Sum(f => f.Length);
    }

    public static void Open(Options o) {
      var start = new ProcessStartInfo(Path.Combine(o.Folder, "python", "pythonw.exe"), "-m thedownloader.window");
      start.WorkingDirectory = o.Folder;
      start.UseShellExecute = false;
      Process.Start(start);
    }

    // Is the app of this folder open? Its files cannot be exchanged then.
    public static bool IsOpen(Options o) {
      string home = Path.Combine(o.Folder, "python") + "\\";
      foreach (string name in new[] { "pythonw", "python" })
        foreach (Process process in Process.GetProcessesByName(name))
          using (process) {
            try { if (process.MainModule.FileName.StartsWith(home, StringComparison.OrdinalIgnoreCase)) return true; }
            catch (Exception) { }   // somebody else's, or gone already
          }
      return false;
    }
  }

  // One thing that grows: the app itself, ffmpeg, Deno. Look.cs draws a mushroom for each.
  public class Part {
    public string Name, Version, Url, Sha;
    public long Bytes;
    public string[] Files;
    public long Got;
    public volatile bool Ready;
    public double Share { get { return Ready ? 1 : Bytes == 0 ? 0 : Math.Min(.97, .97 * Got / Bytes); } }
  }

  public class Work {
    static readonly string[] Pieces = { "src", "ui", "python", "licences", "pyproject.toml", "installed.json", "Uninstall.exe" };

    readonly Options o;
    public readonly List<Part> Parts = new List<Part>();
    public volatile string Doing = "";
    public volatile bool Stop;

    public Work(Options options) {
      o = options;
      Parts.Add(new Part { Name = App.Name, Version = App.Version, Bytes = 1 });
      using (var reader = new StreamReader(App.Resource("parts.txt"))) {
        string line;
        while ((line = reader.ReadLine()) != null) {
          if (line.StartsWith("#") || line.Trim() == "") continue;
          string[] f = line.Split('|').Select(x => x.Trim()).ToArray();
          Parts.Add(new Part { Name = f[0], Version = f[1], Url = f[2], Sha = f[3], Bytes = long.Parse(f[4], CultureInfo.InvariantCulture),
                               Files = f[5].Split(',').Select(x => x.Trim()).ToArray() });
        }
      }
      foreach (Part part in Parts) if (part.Url != null && Have(part)) part.Ready = true;
    }

    string At(params string[] names) { return Path.Combine(new[] { o.Folder }.Concat(names).ToArray()); }
    string Note(Part part) { return At("tools", part.Name + ".txt"); }

    bool Have(Part part) {
      try { return File.ReadAllText(Note(part)).Trim() == part.Version && part.Files.All(f => File.Exists(At("tools", f))); }
      catch (IOException) { return false; }
    }

    public long ToFetch { get { return Parts.Where(p => p.Url != null && !p.Ready).Sum(p => p.Bytes); } }
    public bool IsThere { get { return File.Exists(At("installed.json")); } }

    // ---- installing and updating -------------------------------------------------

    public void Install() {
      bool update = IsThere;
      Directory.CreateDirectory(o.Folder);
      Room();
      // The app first: it is in here already, so the first mushroom stands at once.
      Doing = "Unpacking the app";
      Wipe(At("new"));
      using (Stream packed = App.Resource("app.zip")) Unpack(packed, At("new"), Parts[0]);
      foreach (Part part in Parts.Where(p => p.Url != null && !p.Ready)) Fetch(part);
      WindowEngine();
      Doing = "Putting everything in its place";
      Exchange();
      if (!update || o.UpdatePid == 0) Links.Create(o, false); else Links.Create(o, true);
      App.Register(o);
      Parts[0].Ready = true;
    }

    // After a stop or a failure: no half things stay behind. An app that was there before stays whole.
    public void Tidy() {
      var rest = new List<string> { "new", "half" };
      if (!IsThere) rest.Add("tools");
      foreach (string name in rest) try { Wipe(At(name)); } catch (Exception) { }
      if (!IsThere) try { Directory.Delete(o.Folder); } catch (IOException) { }
    }

    void Room() {
      long needed = 250L * 1000 * 1000 + (ToFetch > 0 ? 500L * 1000 * 1000 : 0);
      var drive = new DriveInfo(Path.GetPathRoot(o.Folder));
      if (drive.AvailableFreeSpace < needed)
        throw new Trouble("There is not enough room on drive " + drive.Name.TrimEnd('\\') + " The app needs about " + needed / 1000000 + " MB. Make some room, then try again.");
    }

    void Check() { if (Stop) throw new Stopped(); }

    void Unpack(Stream packed, string folder, Part part) {
      string home = Path.GetFullPath(folder) + "\\";
      using (var archive = new ZipArchive(packed, ZipArchiveMode.Read)) {
        part.Bytes = Math.Max(1, archive.Entries.Sum(e => e.Length));
        foreach (ZipArchiveEntry entry in archive.Entries) {
          Check();
          string file = Path.GetFullPath(Path.Combine(folder, entry.FullName));
          if (!file.StartsWith(home, StringComparison.OrdinalIgnoreCase)) throw new Trouble("The setup file is damaged. Download it again.");
          if (entry.FullName.EndsWith("/")) { Directory.CreateDirectory(file); continue; }
          Directory.CreateDirectory(Path.GetDirectoryName(file));
          entry.ExtractToFile(file, true);
          part.Got += entry.Length;
        }
      }
    }

    void Fetch(Part part) {
      string half = At("half", part.Name + ".zip");
      Directory.CreateDirectory(At("half"));
      Doing = "Getting " + part.Name;
      Download(part.Url, half, part);
      Doing = "Checking " + part.Name;
      using (Stream file = File.OpenRead(half)) {
        using (var sha = SHA256.Create())
          if (BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant() != part.Sha) {
            file.Close();
            File.Delete(half);
            throw new Trouble(part.Name + " did not arrive in one piece. Try again.");
          }
      }
      Doing = "Unpacking " + part.Name;
      Directory.CreateDirectory(At("tools"));
      File.Delete(Note(part));
      using (var archive = ZipFile.OpenRead(half))
        foreach (string wanted in part.Files) {
          Check();
          ZipArchiveEntry entry = archive.Entries.First(e => e.Name.Equals(wanted, StringComparison.OrdinalIgnoreCase));
          entry.ExtractToFile(At("tools", wanted), true);
        }
      File.WriteAllText(Note(part), part.Version);
      File.Delete(half);
      part.Ready = true;
    }

    // Carries on where it was when the connection drops, a few times.
    void Download(string url, string file, Part part) {
      ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
      File.Delete(file);
      part.Got = 0;
      for (int attempt = 1; ; attempt++) {
        try {
          var request = (HttpWebRequest)WebRequest.Create(url);
          request.UserAgent = "setup/1.0";
          request.Timeout = 30000;
          request.ReadWriteTimeout = 30000;
          if (part.Got > 0) request.AddRange(part.Got);
          using (var answer = (HttpWebResponse)request.GetResponse())
          using (Stream from = answer.GetResponseStream()) {
            if (answer.ResponseUri.Scheme != request.RequestUri.Scheme) throw new Trouble(part.Name + " came from a place that is not safe, so it was not used.");
            bool carriesOn = answer.StatusCode == HttpStatusCode.PartialContent;
            if (!carriesOn) part.Got = 0;
            using (var to = new FileStream(file, carriesOn ? FileMode.Append : FileMode.Create)) {
              var box = new byte[128 * 1024];
              int count;
              while ((count = from.Read(box, 0, box.Length)) > 0) {
                Check();
                to.Write(box, 0, count);
                part.Got += count;
              }
            }
          }
          if (part.Bytes > 0 && part.Got < part.Bytes) throw new IOException("cut short");
          return;
        } catch (Exception problem) {
          if (!(problem is WebException || (problem is IOException && !IsFull(problem)))) throw;
          var answer = problem is WebException ? ((WebException)problem).Response as HttpWebResponse : null;
          if (answer != null && (int)answer.StatusCode < 500 && (int)answer.StatusCode != 429 && (int)answer.StatusCode != 408)
            throw new Trouble(part.Name + " is not where it used to be. Look for a newer setup on the app's page.");
          if (attempt >= 5) throw new Trouble("The internet is gone, or too slow. Check your connection, then try again.");
          for (int i = 0; i < attempt * 10; i++) { Check(); Thread.Sleep(200); }
        }
      }
    }

    static bool IsFull(Exception problem) { return (Marshal.GetHRForException(problem) & 0xFFFF) == 112; }   // the drive is full

    // The app's window is drawn by WebView2, which Windows 11 has. Some Windows 10 PCs don't.
    void WindowEngine() {
      const string id = @"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";
      foreach (string place in new[] { @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\", @"HKEY_LOCAL_MACHINE\SOFTWARE\", @"HKEY_CURRENT_USER\Software\" }) {
        var version = Registry.GetValue(place + id, "pv", null) as string;
        if (!string.IsNullOrEmpty(version) && version != "0.0.0.0") return;
      }
      Doing = "Getting WebView2 from Microsoft";
      string file = At("half", "webview2.exe");
      Directory.CreateDirectory(At("half"));
      Download("https://go.microsoft.com/fwlink/p/?LinkId=2124703", file, new Part { Name = "WebView2" });
      // This address always gives the newest file, so there is no checksum to compare. Its signature says whose it is.
      // The file stays open meanwhile, so nobody can exchange it between the look and the start.
      using (new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read)) {
        if (!Signature.IsMicrosofts(file)) throw new Trouble("WebView2 did not arrive as Microsoft made it, so it was not started. Run Windows Update, then try again.");
        using (Process process = Process.Start(new ProcessStartInfo(file, "/silent /install") { UseShellExecute = false })) {
          while (!process.WaitForExit(200)) Check();
          if (process.ExitCode != 0) throw new Trouble("WebView2 could not be installed. It is the part of Windows that draws the app's window. Run Windows Update, then try again.");
        }
      }
    }

    // Out with the old, in with the new. If anything goes wrong half way, the old one comes back.
    void Exchange() {
      Wipe(At("old"));
      Directory.CreateDirectory(At("old"));
      var moved = new List<string>();
      var placed = new List<string>();
      try {
        foreach (string piece in Pieces) {
          if (Directory.Exists(At(piece)) || File.Exists(At(piece))) { Move(At(piece), At("old", piece)); moved.Add(piece); }
          Move(At("new", piece), At(piece));
          placed.Add(piece);
        }
      } catch (Exception problem) {
        foreach (string piece in placed) try { Wipe(At(piece)); } catch (Exception) { }
        foreach (string piece in moved) try { Move(At("old", piece), At(piece)); } catch (Exception) { }
        try { Directory.Delete(At("old")); } catch (IOException) { }   // empty, unless something could not come back
        if (problem is IOException || problem is UnauthorizedAccessException)
          throw new Trouble("Windows would not let go of some files. Close THE Downloader if it is open, then try again.");
        throw;
      }
      foreach (string rest in new[] { "old", "new", "half" }) try { Wipe(At(rest)); } catch (Exception) { }   // the next update tries again
    }

    // A virus scanner may still be looking at new files, so it is tried for a while.
    static void Move(string from, string to) {
      for (int attempt = 0; ; attempt++) {
        try {
          if (Directory.Exists(from)) Directory.Move(from, to); else File.Move(from, to);
          return;
        } catch (Exception problem) {
          if (attempt >= 20 || problem is FileNotFoundException || !(problem is IOException || problem is UnauthorizedAccessException)) throw;
          Thread.Sleep(300);
        }
      }
    }

    static void Wipe(string path) {
      for (int attempt = 0; ; attempt++) {
        try {
          if (Directory.Exists(path)) {
            foreach (string file in Directory.GetFiles(path, "*", SearchOption.AllDirectories))
              if ((File.GetAttributes(file) & FileAttributes.ReadOnly) != 0) File.SetAttributes(file, FileAttributes.Normal);
            Directory.Delete(path, true);
          } else if (File.Exists(path)) File.Delete(path);
          return;
        } catch (Exception problem) {
          if (attempt >= 10 || !(problem is IOException || problem is UnauthorizedAccessException)) throw;
          Thread.Sleep(300);
        }
      }
    }

    // ---- taking it away again ------------------------------------------------------

    public void Remove(bool settingsToo) {
      if (!IsThere) throw new Trouble("The app is not in " + o.Folder + " any more.");
      // Uninstall.exe last: as long as it is there, this can be tried again.
      var all = new[] { "new", "old", "half", "src", "ui", "python", "licences", "tools", ".engine", "pyproject.toml" };
      Links.Remove(o);
      for (int i = 0; i < all.Length; i++) {
        try { Wipe(At(all[i])); }
        catch (Exception) { throw new Trouble("Windows would not let go of some files. Close THE Downloader if it is open, then try again."); }
        Parts[0].Got = i; Parts[0].Bytes = all.Length;
      }
      if (settingsToo && o.Links == "")
        foreach (var place in new[] { Environment.SpecialFolder.ApplicationData, Environment.SpecialFolder.LocalApplicationData })
          Wipe(Path.Combine(Environment.GetFolderPath(place), App.Name));
      Wipe(At("before"));
      Wipe(At("installed.json"));
      Wipe(At("Uninstall.exe"));
      App.Unregister(o);
      try { Directory.Delete(o.Folder); } catch (IOException) { }   // something of the user's is in there: it stays
    }
  }

  // Is a program signed, unchanged since then, and signed by Microsoft? Windows itself answers the first two.
  static class Signature {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct TrustFile { public int Size; public string Path; public IntPtr File; public IntPtr Subject; }

    [StructLayout(LayoutKind.Sequential)]
    struct TrustData {
      public int Size; public IntPtr Policy, Sip; public int Ui, Revocation, Kind; public IntPtr File;
      public int Action; public IntPtr State, Url; public int Flags, Context; public IntPtr Settings;
    }

    [DllImport("wintrust.dll")] static extern int WinVerifyTrust(IntPtr window, ref Guid action, ref TrustData data);

    public static bool IsMicrosofts(string path) {
      var file = new TrustFile { Size = Marshal.SizeOf(typeof(TrustFile)), Path = path };
      IntPtr memory = Marshal.AllocHGlobal(file.Size);
      try {
        Marshal.StructureToPtr(file, memory, false);
        var generic = new Guid("00AAC56B-CD44-11d0-8CC2-00C04FC295EE");   // WINTRUST_ACTION_GENERIC_VERIFY_V2
        // Ui 2 = ask nothing, Kind 1 = a file, Action 1 / 2 = look / let go again
        var data = new TrustData { Size = Marshal.SizeOf(typeof(TrustData)), Ui = 2, Kind = 1, File = memory, Action = 1 };
        int answer = WinVerifyTrust(new IntPtr(-1), ref generic, ref data);
        data.Action = 2;
        WinVerifyTrust(new IntPtr(-1), ref generic, ref data);
        if (answer != 0) return false;
        using (var signer = new X509Certificate2(X509Certificate.CreateFromSignedFile(path)))
          return signer.GetNameInfo(X509NameType.SimpleName, false) == "Microsoft Corporation";
      } catch (CryptographicException) {
        return false;
      } finally {
        Marshal.DestroyStructure(memory, typeof(TrustFile));
        Marshal.FreeHGlobal(memory);
      }
    }
  }

  // ---- shortcuts ---------------------------------------------------------------------
  // They carry the same app ID as the open window, so a pinned shortcut and the window share one taskbar button.

  [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
  interface IShellLinkW {
    void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder file, int size, IntPtr data, uint flags);
    void GetIDList(out IntPtr list);
    void SetIDList(IntPtr list);
    void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder name, int size);
    void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string name);
    void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder dir, int size);
    void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string dir);
    void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder args, int size);
    void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string args);
    void GetHotkey(out short key);
    void SetHotkey(short key);
    void GetShowCmd(out int show);
    void SetShowCmd(int show);
    void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int size, out int index);
    void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int index);
    void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, uint reserved);
    void Resolve(IntPtr window, uint flags);
    void SetPath([MarshalAs(UnmanagedType.LPWStr)] string file);
  }

  [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
  interface IPropertyStore {
    void GetCount(out uint count);
    void GetAt(uint index, out PropertyKey key);
    void GetValue(ref PropertyKey key, out PropVariant value);
    void SetValue(ref PropertyKey key, ref PropVariant value);
    void Commit();
  }

  [StructLayout(LayoutKind.Sequential, Pack = 4)]
  struct PropertyKey { public Guid Format; public uint Id; }

  [StructLayout(LayoutKind.Explicit)]
  struct PropVariant { [FieldOffset(0)] public ushort Type; [FieldOffset(8)] public IntPtr Text; }

  [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
  class ShellLink {}

  static class Links {
    static string[] Places(Options o) {
      if (o.Links != "") return new[] { Path.Combine(o.Links, "programs"), Path.Combine(o.Links, "desktop") };
      return new[] { Environment.GetFolderPath(Environment.SpecialFolder.Programs), Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory) };
    }

    static bool IsOurs(Options o, string file) {
      var link = (IShellLinkW)new ShellLink();
      ((IPersistFile)link).Load(file, 0);
      var target = new StringBuilder(1024);
      link.GetPath(target, target.Capacity, IntPtr.Zero, 4);   // 4 = as it was written
      return target.ToString().StartsWith(o.Folder + "\\", StringComparison.OrdinalIgnoreCase);
    }

    static string Before(Options o, int place) { return Path.Combine(o.Folder, "before", place + ".lnk"); }

    // onlyRenew: an update does not bring back a shortcut the user has thrown away.
    public static void Create(Options o, bool onlyRenew) {
      string[] places = Places(o);
      for (int i = 0; i < places.Length; i++) {
        string file = Path.Combine(places[i], App.Name + ".lnk");
        if (onlyRenew && !File.Exists(file)) continue;
        Directory.CreateDirectory(places[i]);
        if (File.Exists(file) && !IsOurs(o, file)) {
          // Another copy of the app is on this PC. Its shortcut is kept, and comes back when this one is removed.
          Directory.CreateDirectory(Path.GetDirectoryName(Before(o, i)));
          File.Copy(file, Before(o, i), true);
        }
        Write(o, file);
      }
    }

    public static void Remove(Options o) {
      string[] places = Places(o);
      for (int i = 0; i < places.Length; i++) {
        string file = Path.Combine(places[i], App.Name + ".lnk");
        if (!File.Exists(file) || !IsOurs(o, file)) continue;
        File.Delete(file);
        if (File.Exists(Before(o, i))) File.Move(Before(o, i), file);
      }
    }

    static void Write(Options o, string file) {
      var link = (IShellLinkW)new ShellLink();
      link.SetPath(Path.Combine(o.Folder, "python", "pythonw.exe"));
      link.SetArguments("-m thedownloader.window");
      link.SetWorkingDirectory(o.Folder);
      link.SetIconLocation(Path.Combine(o.Folder, "src", "thedownloader", "assets", "icon.ico"), 0);
      link.SetDescription("Download music and videos from YouTube and your Spotify playlists");
      var key = new PropertyKey { Format = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), Id = 5 };   // System.AppUserModel.ID
      var value = new PropVariant { Type = 31, Text = Marshal.StringToCoTaskMemUni(App.Id) };              // 31 = text
      try {
        var store = (IPropertyStore)link;
        store.SetValue(ref key, ref value);
        store.Commit();
      } finally {
        Marshal.FreeCoTaskMem(value.Text);
      }
      ((IPersistFile)link).Save(file, true);
    }
  }
}
