// The setup's window: a clearing in the app's forest. Each part of the app is a small mushroom that grows
// while it is fetched, and the big one, the app itself, grows with all of them. Taking the app away again
// lets them sink back into the ground.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace TheDownloader {

  static class Colours {
    public static Color Of(string hex) { return ColorTranslator.FromHtml(hex); }
    public static readonly Color Edge = Of("#020f08"), Base = Of("#063420"), Raised = Of("#0f6239"), Ink = Of("#f8efd8"), Soft = Of("#e2cfae"),
      Accent = Of("#ff7fb6"), AccentDark = Of("#c4467f"), AccentInk = Of("#3a0a22"), Good = Of("#a6f29b"), Rose = Of("#ff7a66"),
      Wood = Of("#5c3520"), WoodLit = Of("#7d4a2a"), WoodDark = Of("#27140c"), Handle = Of("#d9a066"), Grass = Of("#1d7a45");
  }

  // The app's own letters, carried inside the setup.
  static class Letters {
    static readonly PrivateFontCollection Box = new PrivateFontCollection();
    static readonly Dictionary<string, Font> Made = new Dictionary<string, Font>();

    public static void Load() {
      foreach (string name in new[] { "jersey15.ttf", "nunito600.ttf", "nunito800.ttf" })
        using (Stream stream = App.Resource(name)) {
          var bytes = new byte[stream.Length];
          stream.Read(bytes, 0, bytes.Length);
          IntPtr memory = Marshal.AllocCoTaskMem(bytes.Length);   // stays: the letters are read from there for as long as they are used
          Marshal.Copy(bytes, 0, memory, bytes.Length);
          Box.AddMemoryFont(memory, bytes.Length);
        }
    }

    static Font Get(string family, float size) {
      string key = family + size;
      if (!Made.ContainsKey(key)) {
        FontFamily found = Box.Families.FirstOrDefault(f => f.Name.StartsWith(family))   // Windows adds "SemiBold" to some
         ;
        Made[key] = found == null ? new Font("Segoe UI", size, FontStyle.Regular, GraphicsUnit.Pixel) : new Font(found, size, FontStyle.Regular, GraphicsUnit.Pixel);
      }
      return Made[key];
    }
    public static Font Title(float size) { return Get("Jersey 15", size); }
    public static Font Text(float size) { return Get("NunitoSetup600", size); }
    public static Font Strong(float size) { return Get("NunitoSetup800", size); }
  }

  // A 16 by 16 mushroom, the same drawing as the app's mascot (design/make_mascots.py), with other hats and with closed eyes.
  static class Mushroom {
    static readonly string[] Art = {
      "................", ".....pppppp.....", "...ppppwwpppp...", "..ppwppppppppp..", ".ppwwpppppwwppp.", ".pppppppppwwppp.", ".ppppwppppppppp.",
      ".dddddddddddddd.", "...wwwwwwwwww...", "...wwkwwwwkww...", "...wwkwwwwkww...", "...wwwwrrwwww...", "....wwwwwwww....", "....wwwwwwww....",
      "....ww....ww....", "................" };

    public static Bitmap Draw(string hat, string shade, bool asleep) {
      var picture = new Bitmap(16, 16, PixelFormat.Format32bppArgb);
      for (int y = 0; y < 16; y++)
        for (int x = 0; x < 16; x++) {
          char c = Art[y][x];
          if (asleep && y == 9 && c == 'k') c = 'w';
          if (asleep && y == 10 && (x == 4 || x == 11)) c = 'k';   // two dashes instead of two eyes
          if (c == '.') continue;
          picture.SetPixel(x, y, Colours.Of(c == 'p' ? hat : c == 'd' ? shade : c == 'w' ? "#f8efd8" : c == 'k' ? "#020f08" : "#ff7a66"));
        }
      return picture;
    }
  }

  // A button like the app's: it stands on a hard shadow and goes down when it is pressed.
  class Key : Button {
    readonly Window home;
    public bool Quiet, Ticked;   // Quiet: a box to tick instead of a big button
    bool over, down;

    public Key(Window window) {
      home = window;
      SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
      Cursor = Cursors.Hand;
    }
    protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { over = down = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); base.OnMouseDown(e); }
    protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }

    public RectangleF Place;   // in the window's own measure
    protected override void OnPaint(PaintEventArgs e) {
      Graphics g = e.Graphics;
      home.PaintBehind(g, this);
      home.Measure(g);
      float w = Place.Width, h = Place.Height;
      if (Quiet) {
        using (var edge = new SolidBrush(over || (Focused && ShowFocusCues) ? Colours.Ink : Colours.Handle)) g.FillRectangle(edge, 0, 6, 18, 18);
        using (var hole = new SolidBrush(Colours.WoodDark)) g.FillRectangle(hole, 2, 8, 14, 14);
        if (Ticked) using (var tick = new SolidBrush(Colours.Accent)) {
          for (int i = 0; i < 3; i++) g.FillRectangle(tick, 4 + 2 * i, 14 + 2 * i, 2, 3);
          for (int i = 0; i < 3; i++) g.FillRectangle(tick, 9 + 2 * i, 16 - 2 * i, 2, 3);
        }
        using (var ink = new SolidBrush(over ? Colours.Ink : Colours.Soft)) g.DrawString(Text, Letters.Strong(15), ink, 27, 5, StringFormat.GenericTypographic);
        return;
      }
      float drop = down ? 4 : over ? 0 : 1;
      using (var shadow = new SolidBrush(Colours.WoodDark)) Round(g, shadow, 0, 5, w, h - 5, 9);
      using (var face = new SolidBrush(over ? Colours.Of("#ff93c1") : Colours.Accent)) Round(g, face, 0, drop, w, h - 6, 9);
      if (Focused && ShowFocusCues) using (var pen = new Pen(Colours.Ink, 2)) g.DrawPath(pen, Path(3, drop + 3, w - 6, h - 12, 7));
      using (var ink = new SolidBrush(Colours.AccentInk))
      using (var middle = new StringFormat(StringFormat.GenericTypographic) { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
        g.DrawString(Text, Letters.Title(25), ink, new RectangleF(0, drop - 1, w, h - 6), middle);
    }
    static GraphicsPath Path(float x, float y, float w, float h, float r) {
      var path = new GraphicsPath();
      path.AddArc(x, y, 2 * r, 2 * r, 180, 90); path.AddArc(x + w - 2 * r, y, 2 * r, 2 * r, 270, 90);
      path.AddArc(x + w - 2 * r, y + h - 2 * r, 2 * r, 2 * r, 0, 90); path.AddArc(x, y + h - 2 * r, 2 * r, 2 * r, 90, 90);
      path.CloseFigure();
      return path;
    }
    static void Round(Graphics g, Brush brush, float x, float y, float w, float h, float r) {
      g.SmoothingMode = SmoothingMode.AntiAlias;
      using (GraphicsPath path = Path(x, y, w, h, r)) g.FillPath(brush, path);
    }
  }

  class Cross : Key {
    bool over;
    readonly Window home;
    public Cross(Window window) : base(window) { home = window; AccessibleName = "Close"; }
    protected override void OnMouseEnter(EventArgs e) { over = true; base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { over = false; base.OnMouseLeave(e); }
    protected override void OnPaint(PaintEventArgs e) {
      Graphics g = e.Graphics;
      home.PaintBehind(g, this);
      home.Measure(g);
      using (var shadow = new SolidBrush(Colours.Edge)) g.FillRectangle(shadow, 0, 3, 34, 25);
      using (var face = new SolidBrush(over ? Colours.Of("#ff9585") : Colours.Rose)) g.FillRectangle(face, 0, 0, 34, 25);
      using (var ink = new SolidBrush(Colours.Edge))
        for (int i = 0; i < 5; i++) { g.FillRectangle(ink, 12 + 2 * i, 7 + 2 * i, 2, 2); g.FillRectangle(ink, 20 - 2 * i, 7 + 2 * i, 2, 2); }
    }
  }

  enum Scene { Welcome, Busy, Closing, Ready, Failed, Ask, Leaving, Gone }

  class Window : Form {
    const int Wide = 760, High = 480, Floor = 434;   // Floor: where feet stand on the path
    static readonly RectangleF Sign = new RectangleF(38, 74, 408, 264);

    readonly Options o;
    readonly float scale;
    readonly Bitmap forest;
    Bitmap behind;                       // the forest and the sign, drawn once
    readonly Bitmap awake, asleep;
    readonly Bitmap[] small, smallAsleep;
    readonly Key main, other;
    readonly System.Windows.Forms.Timer clock = new System.Windows.Forms.Timer();
    readonly Stopwatch time = Stopwatch.StartNew();
    readonly bool still;                 // Windows' own "Animation effects" switch is off
    readonly Random dice = new Random(7);
    readonly float[,] dust = new float[16, 4];
    readonly List<float[]> spores = new List<float[]>();

    Scene scene;
    Work work;
    Thread worker;
    Exception ended;
    volatile bool finished;
    bool settingsToo;
    double sceneSince, shown, lastTick, nextPicture;
    readonly double[] grown = new double[4], popped = { -9, -9, -9, -9 };
    int picture;

    public Window(Options options) {
      o = options;
      using (Graphics g = CreateGraphics()) scale = o.Scale > 0 ? o.Scale : g.DpiX / 96f;
      Text = o.Remove ? "Remove " + App.Name : App.Name + " Setup";
      FormBorderStyle = FormBorderStyle.None;
      StartPosition = FormStartPosition.CenterScreen;
      ClientSize = new Size((int)(Wide * scale), (int)(High * scale));
      BackColor = Colours.Base;
      Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
      SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
      bool animated = true;
      SystemParametersInfo(0x1042, 0, ref animated, 0);   // SPI_GETCLIENTAREAANIMATION
      still = !animated;

      using (Stream stream = App.Resource("forest.png")) forest = new Bitmap(stream);
      awake = Mushroom.Draw("#ff7fb6", "#c4467f", false);
      asleep = Mushroom.Draw("#ff7fb6", "#c4467f", true);
      var hats = new[] { new[] { "#ff7a66", "#c4503f" }, new[] { "#8fdcf0", "#4a93ab" }, new[] { "#f2c14e", "#b9832b" } };
      small = hats.Select(h => Mushroom.Draw(h[0], h[1], false)).ToArray();
      smallAsleep = hats.Select(h => Mushroom.Draw(h[0], h[1], true)).ToArray();
      for (int i = 0; i < 16; i++) { dust[i, 0] = dice.Next(Wide); dust[i, 1] = dice.Next(80, 420); dust[i, 2] = (float)dice.NextDouble() * 6.3f; dust[i, 3] = 4 + dice.Next(8); }

      main = new Key(this); other = new Key(this) { Quiet = true };
      var close = new Cross(this);
      Put(close, 712, 14, 34, 28);
      Put(main, Sign.X + 26, Sign.Bottom - 74, 150, 50);
      Put(other, Sign.X + 200, Sign.Bottom - 64, 190, 30);
      close.Click += delegate { Close(); };
      main.Click += delegate { Press(); };
      other.Click += delegate { PressOther(); };
      main.TabIndex = 0; other.TabIndex = 1; close.TabIndex = 2;
      AcceptButton = main;
      KeyPreview = true;
      KeyDown += delegate(object s, KeyEventArgs e) { if (e.KeyCode == Keys.Escape && scene != Scene.Busy) Close(); };   // a stray Esc does not stop an installation
      MouseDown += delegate(object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) { ReleaseCapture(); SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr.Zero); } };

      work = new Work(o);
      if (o.Remove) { Become(Scene.Ask); for (int i = 0; i < 4; i++) grown[i] = 1; }
      else { Stand(); Become(Scene.Welcome); }
      clock.Interval = 33;
      clock.Tick += delegate { Tick(); };
      clock.Start();
      Shown += delegate { Activate(); main.Focus(); if (o.UpdatePid != 0 || o.Go) Press(); };
    }

    // What is on this PC already stands there in full.
    bool update;
    double[] weights;
    void Stand() {
      update = work.IsThere;
      weights = work.Parts.Select(p => p.Ready ? 0 : p.Url == null ? 12e6 : (double)p.Bytes).ToArray();
      grown[0] = update ? 1 : .12;
      for (int i = 0; i < work.Parts.Count; i++) grown[i + 1] = work.Parts[i].Ready || (i == 0 && update) ? 1 : 0;
      shown = 0;
    }

    void Put(Key key, float x, float y, float w, float h) {
      key.Place = new RectangleF(x, y, w, h);
      key.Bounds = Rectangle.Round(new RectangleF(x * scale, y * scale, w * scale, h * scale));
      Controls.Add(key);
    }

    // ---- what happens -------------------------------------------------------------

    void Become(Scene next) {
      scene = next;
      sceneSince = time.Elapsed.TotalSeconds;
      main.Visible = scene != Scene.Busy && scene != Scene.Leaving && scene != Scene.Closing;
      main.Text = scene == Scene.Welcome ? (work.IsThere ? "Update" : "Install") : scene == Scene.Ready ? "Open it" : scene == Scene.Failed ? "Try again"
        : scene == Scene.Ask ? "Remove" : "Close";
      other.Visible = scene == Scene.Ask;
      other.Text = "My settings too";
      if (behind != null) behind.Dispose();
      behind = null;
      Invalidate(true);
      if (main.Visible) main.Focus();
    }

    void Press() {
      if (scene == Scene.Ready) { App.Open(o); Close(); return; }
      if (scene == Scene.Gone) { Close(); return; }
      if (App.IsOpen(o)) { Become(Scene.Closing); return; }   // Tick() goes on once it is closed
      Begin();
    }

    void PressOther() { settingsToo = other.Ticked = !settingsToo; other.Invalidate(); behind = null; Invalidate(); }

    void Begin() {
      if (!o.Remove) { work = new Work(o); Stand(); }
      finished = false;
      ended = null;
      bool remove = o.Remove;
      worker = new Thread(delegate() {
        try { if (remove) work.Remove(settingsToo); else work.Install(); }
        catch (Exception problem) { ended = problem; }
        finished = true;
      });
      worker.SetApartmentState(ApartmentState.STA);   // Windows' shortcuts want that
      worker.IsBackground = true;
      worker.Start();
      Become(remove ? Scene.Leaving : Scene.Busy);
    }

    protected override void OnFormClosing(FormClosingEventArgs e) {
      if (scene == Scene.Busy && !finished) {
        // Stop at the next safe moment. What has arrived so far is no app yet, and an old one is still whole.
        work.Stop = true;
        worker.Join(8000);
      }
      if ((scene == Scene.Busy || scene == Scene.Failed) && !o.Remove && worker != null && !worker.IsAlive && ended != null) work.Tidy();
      if (scene == Scene.Leaving && !finished) { e.Cancel = true; return; }
      base.OnFormClosing(e);
    }

    void Tick() {
      double now = time.Elapsed.TotalSeconds, step = Math.Min(.1, now - lastTick);
      lastTick = now;
      if (scene == Scene.Closing && now - sceneSince > .8) {
        if (!App.IsOpen(o)) Begin(); else sceneSince = now;
      }
      if (scene == Scene.Busy) {
        for (int i = 0; i < 3; i++) Grow(i + 1, i == 0 && update ? 1 : work.Parts[i].Share, step, now);
        double sum = weights.Sum(), have = work.Parts.Select((p, i) => weights[i] * p.Share).Sum();
        shown += (have / sum - shown) * Math.Min(1, step * 4);
        Grow(0, update ? 1 : .12 + .88 * shown, step, now);
        if (finished && ended == null && (shown > .985 || now - sceneSince > 600)) {
          if (o.UpdatePid != 0) { App.Open(o); Close(); return; }
          for (int i = 0; i < 4; i++) popped[i] = now + (i == 0 ? 0 : .12 * i);   // one after the other
          Puff(604, 250, 16);
          Become(Scene.Ready);
          if (o.Go) nextPicture = now;
        } else if (finished && ended != null) {
          if (ended is Stopped) { Close(); return; }
          Become(Scene.Failed);
        }
      }
      if (scene == Scene.Leaving) {
        double left = finished && ended == null ? 0 : 1 - .8 * work.Parts[0].Got / Math.Max(1.0, work.Parts[0].Bytes);
        for (int i = 0; i < 4; i++) grown[i] += (left - grown[i]) * Math.Min(1, step * 3);
        if (finished && ended != null) Become(Scene.Failed);
        else if (finished && grown[0] < .03) { grown[0] = grown[1] = grown[2] = grown[3] = 0; spores.Clear(); spores.Add(new float[] { 604, 410, 0, 0, 0, 99999 }); Become(Scene.Gone); }
      }
      if (scene == Scene.Ready && !still && dice.Next(70) == 0) popped[1 + dice.Next(3)] = now;
      for (int i = spores.Count - 1; i >= 0; i--) {
        float[] s = spores[i];
        s[4] += (float)step;
        s[0] += s[2] * (float)step; s[1] += s[3] * (float)step; s[2] *= .96f; s[3] = s[3] * .95f - .35f;
        if (scene == Scene.Gone) { s[0] = 604 + (float)Math.Sin(now * .9) * 26; s[1] = 372 + (float)Math.Sin(now * 1.7) * 9; }
        if (s[4] > s[5]) spores.RemoveAt(i);
      }
      Invalidate();
      Film(now);
    }

    void Grow(int i, double to, double step, double now) {
      bool was = grown[i] >= .999;
      grown[i] += (to - grown[i]) * Math.Min(1, step * 5);
      if (to >= 1 && grown[i] > .985) grown[i] = 1;
      if (!was && grown[i] >= .999) { popped[i] = now; if (i > 0) { Puff(SmallX(i), Floor - 44, 5); popped[0] = Math.Max(popped[0], now); } }
    }

    void Puff(float x, float y, int count) {
      if (still) return;
      for (int i = 0; i < count; i++) {
        double way = dice.NextDouble() * Math.PI * 2, speed = 30 + dice.Next(70);
        spores.Add(new[] { x + dice.Next(-20, 21), y, (float)(Math.Cos(way) * speed), (float)(Math.Sin(way) * speed - 30), 0f, 1.2f + (float)dice.NextDouble() * 1.4f });
      }
    }

    // ---- how it looks ---------------------------------------------------------------

    public void Measure(Graphics g) {
      g.ScaleTransform(scale, scale);
      g.InterpolationMode = InterpolationMode.NearestNeighbor;
      g.PixelOffsetMode = PixelOffsetMode.Half;
      g.TextRenderingHint = TextRenderingHint.AntiAlias;
    }

    public void PaintBehind(Graphics g, Control on) { g.DrawImage(Behind(), new Rectangle(0, 0, on.Width, on.Height), new Rectangle(on.Left, on.Top, on.Width, on.Height), GraphicsUnit.Pixel); }

    Bitmap Behind() {
      if (behind != null) return behind;
      behind = new Bitmap(ClientSize.Width, ClientSize.Height, PixelFormat.Format32bppPArgb);
      using (Graphics g = Graphics.FromImage(behind)) {
        Measure(g);
        g.DrawImage(forest, new RectangleF(0, 0, Wide, High), new RectangleF(238, 480, 380, 240), GraphicsUnit.Pixel);
        DrawSign(g);
        using (var pen = new Pen(Colours.Edge, 2)) g.DrawRectangle(pen, 1, 1, Wide - 2, High - 2);
      }
      return behind;
    }

    static void Box(Graphics g, Color colour, float x, float y, float w, float h) { using (var brush = new SolidBrush(colour)) g.FillRectangle(brush, x, y, w, h); }

    void DrawSign(Graphics g) {
      float x = Sign.X, y = Sign.Y, w = Sign.Width, h = Sign.Height, px = x + 60;
      Box(g, Colours.WoodDark, px - 2, y + h, 32, Floor - y - h); Box(g, Colours.WoodLit, px, y + h, 6, Floor - y - h); Box(g, Colours.Wood, px + 6, y + h, 14, Floor - y - h);
      foreach (int blade in new[] { -10, -4, 4, 14, 24, 32 }) { int tall = 6 + (blade * 7 & 7); Box(g, Colours.Grass, px + blade, Floor - tall + 2, 4, tall); }
      Box(g, Colours.WoodDark, x - 3, y - 3, w + 6, h + 6);
      Box(g, Colours.Wood, x, y, w, h);
      for (float plank = y + 61; plank < y + h - 12; plank += 48) Box(g, Color.FromArgb(150, Colours.WoodDark), x, plank, w, 2);   // two lines of text on each plank
      Box(g, Colours.WoodLit, x, y, w, 3); Box(g, Colours.WoodLit, x, y, 3, h);
      Box(g, Colours.WoodDark, x, y + h - 3, w, 3); Box(g, Colours.WoodDark, x + w - 3, y, 3, h);
      foreach (float nail in new[] { x + 12, x + w - 18 }) { Box(g, Colours.WoodDark, nail, y + 12, 6, 6); Box(g, Colours.Handle, nail, y + 12, 4, 4); }

      string title, text;
      Words(out title, out text);
      using (var ink = new SolidBrush(Colours.Ink)) g.DrawString(title, Letters.Title(36), ink, x + 26, y + 18, StringFormat.GenericTypographic);
      if (text != "") using (var ink = new SolidBrush(Colours.Ink)) Paragraph(g, text, Letters.Text(16), ink, new RectangleF(x + 26, y + 64, w - 46, h - 76));
    }

    // Each line is set by hand, so that the words stand on the planks and not on the gaps between them.
    static void Paragraph(Graphics g, string text, Font font, Brush ink, RectangleF place) {
      float y = place.Y;
      foreach (string block in text.Split('\n')) {
        string line = "";
        foreach (string word in block.Split(' ')) {
          string longer = line == "" ? word : line + " " + word;
          if (g.MeasureString(longer, font, 9999, StringFormat.GenericTypographic).Width > place.Width && line != "") {
            g.DrawString(line, font, ink, place.X, y, StringFormat.GenericTypographic);
            y += 24;
            line = word;
          } else line = longer;
        }
        g.DrawString(line, font, ink, place.X, y, StringFormat.GenericTypographic);
        y += 24;
      }
    }

    void Words(out string title, out string text) {
      title = App.Name; text = "";
      string fetch = Math.Max(1, work.ToFetch / 1000000) + " MB";
      switch (scene) {
        case Scene.Welcome:
          text = work.IsThere
            ? "It is on this PC already. This brings it up to version " + App.Version + ". Your downloads and settings stay as they are."
            : "Your music and videos, downloaded in a forest.\nThe setup fetches the last parts from the internet (" + fetch + ") and puts everything into one folder. That takes a minute or two.";
          break;
        case Scene.Busy: title = update ? "It grows a little" : "It is growing"; break;
        case Scene.Closing: title = "Still open"; text = "THE Downloader is still open. Close it, and this goes on by itself."; break;
        case Scene.Ready: title = update ? "All fresh" : "It has grown"; text = "THE Downloader is on your desktop and in the Start menu."; break;
        case Scene.Failed:
          title = "That did not work";
          text = ended is Trouble ? ended.Message : "Something unexpected happened: " + (ended == null ? "" : ended.Message);
          break;
        case Scene.Ask:
          title = "Remove it?";
          text = settingsToo ? "The app goes, with its settings, its history and the Spotify login.\nYour music and videos stay where they are."
                             : "The app goes. Its settings and history stay, in case you come back.\nYour music and videos stay where they are.";
          break;
        case Scene.Leaving: title = "Back into the ground"; text = "Your music and videos stay where they are."; break;
        case Scene.Gone: title = "All gone"; text = "Only a spore is left. It grows again when you like."; break;
      }
    }

    static float SmallX(int i) { return new[] { 0f, 452f, 502f, 712f }[i]; }

    protected override void OnPaint(PaintEventArgs e) {
      Graphics g = e.Graphics;
      double now = time.Elapsed.TotalSeconds;
      g.DrawImageUnscaled(Behind(), 0, 0);
      Measure(g);
      for (int i = 0; i < 16; i++) {
        float life = (float)(.5 + .5 * Math.Sin(now * .8 + dust[i, 2]));
        float x = still ? dust[i, 0] : (float)((dust[i, 0] + now * dust[i, 3]) % Wide), y = dust[i, 1] + (still ? 0 : (float)Math.Sin(now * .5 + dust[i, 2]) * 8);
        if (!Sign.Contains(x, y)) Box(g, Color.FromArgb((int)(30 + 110 * life), Colours.Ink), (int)x / 2 * 2, (int)y / 2 * 2, 2, 2);
      }
      for (int i = 1; i < 4; i++) DrawMushroom(g, scene == Scene.Ready || scene == Scene.Ask || (scene == Scene.Welcome && update) ? small[i - 1] : smallAsleep[i - 1], SmallX(i), Floor + 4, 3, grown[i], popped[i], now, i);
      bool eyes = (scene == Scene.Ready || scene == Scene.Ask || (scene == Scene.Welcome && update)) && !((now + .3) % 4.1 < .13);
      DrawMushroom(g, eyes ? awake : asleep, 604, Floor, 12, grown[0], popped[0], now, 0);
      foreach (float[] s in spores) {
        float fade = scene == Scene.Gone ? .75f + .25f * (float)Math.Sin(now * 2.2) : 1 - s[4] / s[5];
        int sx = (int)s[0] / 2 * 2, sy = (int)s[1] / 2 * 2;
        if (scene == Scene.Gone) {   // the last one glows
          for (int ring = 3; ring > 0; ring--) { int r = ring * 4; Box(g, Color.FromArgb((int)(26 * fade), Colours.Accent), sx - r, sy - r + 2, 6 + 2 * r, 2 + 2 * r); Box(g, Color.FromArgb((int)(26 * fade), Colours.Accent), sx - r + 2, sy - r, 2 + 2 * r, 6 + 2 * r); }
          Box(g, Colours.Of("#ffd3e6"), sx, sy, 6, 6);
        } else Box(g, Color.FromArgb((int)(255 * Math.Max(0, Math.Min(1, fade))), Colours.Of("#ffd3e6")), sx, sy, 4, 4);
      }
      if (scene == Scene.Busy) DrawProgress(g);
    }

    // Feet on the ground. It breathes a little, and hops when something is done.
    void DrawMushroom(Graphics g, Bitmap picture, float x, float floor, float pixel, double size, double hop, double now, int which) {
      if (size < .02) return;
      double wide = 1, tall = 1, up = 0;
      if (!still) {
        double breath = Math.Sin(now * 2 + which * 1.3) * .012;
        tall += breath; wide -= breath;
        double since = now - hop;
        if (since >= 0 && since < .7) {
          double t = since / .7;
          up = Math.Sin(Math.PI * Math.Min(1, t * 1.25)) * pixel * 3 * (t < .8 ? 1 : 0);
          double press = t < .12 ? -.16 * (t / .12) : t < .7 ? .08 : Math.Sin((t - .7) / .3 * Math.PI) * -.14;
          tall += press; wide -= press * .8;
        }
      }
      float w = (float)(16 * pixel * size * wide), h = (float)(16 * pixel * size * tall);
      float under = h / 16;   // the drawing's last row is empty
      using (var shade = new SolidBrush(Color.FromArgb(90, Colours.Edge))) g.FillRectangle(shade, x - w * .3f, floor - pixel * .4f, w * .6f, Math.Max(2, pixel * .6f));
      g.DrawImage(picture, new RectangleF(x - w / 2, floor - h + under - (float)up, w, h), new RectangleF(0, 0, 16, 16), GraphicsUnit.Pixel);
    }

    void DrawProgress(Graphics g) {
      float x = Sign.X + 26, y = Sign.Y + 64, w = Sign.Width - 52;
      Part current = work.Parts.FirstOrDefault(p => p.Url != null && !p.Ready && p.Got > 0);
      string doing = work.Doing;
      using (var ink = new SolidBrush(Colours.Ink)) g.DrawString(doing, Letters.Strong(16), ink, x, y, StringFormat.GenericTypographic);
      if (current != null && doing.StartsWith("Getting"))
        using (var ink = new SolidBrush(Colours.Soft))
        using (var right = new StringFormat(StringFormat.GenericTypographic) { Alignment = StringAlignment.Far })
          g.DrawString(current.Got / 1000000 + " of " + current.Bytes / 1000000 + " MB", Letters.Text(15), ink, new RectangleF(x, y + 1, w, 24), right);
      Box(g, Colours.WoodDark, x, y + 23, w, 20);
      Box(g, Colours.Edge, x + 3, y + 26, w - 6, 14);
      float full = (int)((w - 10) * Math.Max(0, Math.Min(1, shown)) / 4) * 4;
      Box(g, Colours.Accent, x + 5, y + 28, full, 10); Box(g, Colours.AccentDark, x + 5, y + 35, full, 3);
      using (var ink = new SolidBrush(Colours.Soft)) Paragraph(g, "You can do something else meanwhile.\nClosing this window stops it.", Letters.Text(15), ink, new RectangleF(x, y + 49, w, 80));
    }

    // For trying it out: pictures of the window, about one a second.
    void Film(double now) {
      if (o.Pictures == "" || now < nextPicture) return;
      nextPicture = now + (scene == Scene.Ready || scene == Scene.Gone ? .25 : 1);
      Directory.CreateDirectory(o.Pictures);
      using (var shot = new Bitmap(ClientSize.Width, ClientSize.Height)) {
        DrawToBitmap(shot, new Rectangle(Point.Empty, ClientSize));
        shot.Save(Path.Combine(o.Pictures, (picture++).ToString("000") + "-" + scene + ".png"), ImageFormat.Png);
      }
      if (o.Go && (scene == Scene.Ready || scene == Scene.Gone || scene == Scene.Failed) && now - sceneSince > 3) Close();
    }

    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr window, int message, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(int action, int parameter, ref bool value, int flags);
    protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ClassStyle |= 0x20000; p.Style |= 0x20000; return p; } }   // a shadow, and minimising from the taskbar
  }

  static class Program {
    [STAThread]
    static void Main(string[] args) {
      Options o = Options.Read(args);
      string self = Application.ExecutablePath;
      if (!App.HasPayload && !o.Remove) {
        // The copy that lives beside the app: it cannot delete itself, so a copy of it in the temporary folder does the work.
        string home = Path.GetDirectoryName(self), copy = Path.Combine(Path.GetTempPath(), "THE-Downloader-Remove-" + Process.GetCurrentProcess().Id + ".exe");
        File.Copy(self, copy, true);
        string rest = string.Join(" ", args.Select(a => a.Contains(" ") ? "\"" + a + "\"" : a).ToArray());
        Process.Start(new ProcessStartInfo(copy, "/remove /folder \"" + home + "\" " + rest) { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
        return;
      }
      bool first;
      using (new Mutex(true, "THE-Downloader-Setup", out first)) {
        if (!first) return;   // it is open already
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Letters.Load();
        if (o.UpdatePid != 0) try { using (Process app = Process.GetProcessById(o.UpdatePid)) app.WaitForExit(60000); } catch (ArgumentException) { }   // gone already
        Application.Run(new Window(o));
      }
    }
  }
}
