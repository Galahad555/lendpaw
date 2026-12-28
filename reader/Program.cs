using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Item
{
    public string title { get; set; }
    public string whole { get; set; }
    public string cents { get; set; }
    public string currency { get; set; }
    public string link { get; set; }
    public bool freeShipping { get; set; }

    public decimal? Price => !string.IsNullOrEmpty(whole) && decimal.TryParse(whole + "." + (string.IsNullOrEmpty(cents) ? "0" : cents),
        NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var d) ? d : (decimal?)null;

    public string Key
    {
        get
        {
            var m = Regex.Match(Uri.UnescapeDataString(link ?? ""), @"ML[A-Z]-?U?\d{6,}");
            return m.Success ? m.Value.Replace("-", "") : title + "|" + whole;
        }
    }
}

class PageData
{
    public List<Item> items { get; set; }
    public string next { get; set; }
    public bool empty { get; set; }
}

/// A job from Lendpaw: MLReader.exe --job job.json  (leaves the result in "output" and its progress in "output".progress)
class Job
{
    public string query { get; set; }
    public int pages { get; set; }
    public bool cheapest { get; set; }
    public string site { get; set; }
    public string output { get; set; }
}

class MainWindow : Form
{
    static readonly bool Spanish = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "es";
    static string T(string en, string es) => Spanish ? es : en;
    static readonly string[] Sites = { "com.ar", "com.mx", "com.br", "cl", "com.co", "com.uy", "com.pe", "com.ec", "com.ve", "com.bo", "com.py" };

    readonly TextBox query = new TextBox { Width = 360 };
    readonly ComboBox site = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 80 };
    readonly NumericUpDown pages = new NumericUpDown { Minimum = 1, Maximum = 20, Value = 5, Width = 50 };
    readonly CheckBox cheapest = new CheckBox { Text = T("Ask for cheapest first", "Pedir más baratos primero"), AutoSize = true };
    readonly CheckBox discarded = new CheckBox { Text = T("Show discarded too", "Ver también los descartados"), AutoSize = true };
    readonly Button search = new Button { Text = T("Search", "Buscar"), AutoSize = true };
    readonly Button stop = new Button { Text = T("Stop", "Detener"), AutoSize = true, Enabled = false };
    readonly Button export = new Button { Text = T("Save for Excel", "Guardar para Excel"), AutoSize = true };
    readonly DataGridView table = new DataGridView();
    readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill };
    readonly ToolStripStatusLabel status = new ToolStripStatusLabel(T("Type what you are looking for and press Search.", "Escribí qué buscás y apretá Buscar."));
    readonly Dictionary<string, Item> all = new Dictionary<string, Item>();
    readonly string js;
    readonly string csvOutput; // set by --csv
    readonly Job job;          // set by --job
    bool Unattended => csvOutput != null || job != null;
    bool cancel, askedSomething;
    int lastStatus, pagesRead;
    string problem = "";

    protected override bool ShowWithoutActivation => job != null; // never steals the focus

    public MainWindow(string[] args)
    {
        using (var r = new StreamReader(typeof(MainWindow).Assembly.GetManifestResourceStream("extract.js"))) js = r.ReadToEnd();
        Text = T("Mercado Libre search", "Buscador de Mercado Libre");
        Size = new Size(1280, 760);
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Segoe UI", 10);
        site.Items.AddRange(Sites);
        site.SelectedIndex = 0;

        var bar = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, Padding = new Padding(8) };
        Label L(string t) => new Label { Text = t, AutoSize = true, Margin = new Padding(3, 7, 3, 0) };
        bar.Controls.AddRange(new Control[] { query, site, L(T("Pages:", "Páginas:")), pages, search, stop, export, cheapest, discarded });
        var help = new Label
        {
            Dock = DockStyle.Top, AutoSize = true, ForeColor = Color.DimGray, Padding = new Padding(10, 0, 0, 6),
            Text = T("Only titles with ALL the words are listed.  Variants: espejo/mirror   Exclude: -funda   Double click opens the listing.",
                     "Solo se listan títulos con TODAS las palabras.  Variantes: espejo/mirror   Excluir: -funda   Doble clic abre la publicación.")
        };

        table.Dock = DockStyle.Fill;
        table.ReadOnly = true;
        table.AllowUserToAddRows = false;
        table.RowHeadersVisible = false;
        table.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
        table.BackgroundColor = Color.White;
        table.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = T("Name", "Nombre"), AutoSizeMode = DataGridViewAutoSizeColumnMode.Fill });
        table.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = "", Width = 45 });
        table.Columns.Add(new DataGridViewTextBoxColumn
        {
            HeaderText = T("Price", "Precio"), Width = 110, ValueType = typeof(decimal),
            DefaultCellStyle = new DataGridViewCellStyle { Format = "N2", Alignment = DataGridViewContentAlignment.MiddleRight }
        });
        table.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = T("Shipping", "Envío"), Width = 75 });

        var split = new SplitContainer { Dock = DockStyle.Fill, Size = new Size(1200, 600), SplitterDistance = 720 };
        split.Panel1.Controls.Add(table);
        split.Panel2.Controls.Add(web);
        var foot = new StatusStrip();
        foot.Items.Add(status);
        Controls.Add(split);
        Controls.Add(help);
        Controls.Add(bar);
        Controls.Add(foot);
        AcceptButton = search;

        search.Click += async (s, e) => await Search();
        stop.Click += (s, e) => cancel = true;
        export.Click += (s, e) => Export();
        discarded.CheckedChanged += (s, e) => Fill();
        query.TextChanged += (s, e) => { if (all.Count > 0) Fill(); };
        table.CellDoubleClick += (s, e) =>
        {
            if (e.RowIndex < 0) return;
            var link = ((Item)table.Rows[e.RowIndex].Tag).link;
            if (Uri.TryCreate(link, UriKind.Absolute, out var u) && u.Scheme == "https") Process.Start(link);
        };

        // Command line: MLReader.exe "query" --pages 2 --site com.ar --cheapest --csv output.csv
        for (int i = 0; i < args.Length; i++)
        {
            bool value = i + 1 < args.Length;
            if (args[i] == "--job" && value) job = Json().Deserialize<Job>(File.ReadAllText(args[++i], Encoding.UTF8));
            else if (args[i] == "--pages" && value) pages.Value = int.Parse(args[++i]);
            else if (args[i] == "--site" && value) SetSite(args[++i]);
            else if (args[i] == "--csv" && value) csvOutput = args[++i];
            else if (args[i] == "--cheapest") cheapest.Checked = true;
            else query.Text = args[i];
        }
        if (job != null)
        {
            query.Text = job.query;
            pages.Value = Math.Max(1, Math.Min(20, job.pages));
            cheapest.Checked = job.cheapest;
            SetSite(job.site);
            WindowState = FormWindowState.Minimized;
        }
        Shown += async (s, e) =>
        {
            bool ready = await StartBrowser();
            if (!Unattended) return;
            if (ready) await Search();
            if (job != null) SaveJob();
            else SaveCsv(csvOutput);
            Close();
        };
    }

    void SetSite(string s)
    {
        if (Array.IndexOf(Sites, s) >= 0) site.SelectedItem = s;
    }

    string SearchUrl(string words)
    {
        var s = (string)site.SelectedItem;
        var host = s == "com.br" ? "lista.mercadolivre.com.br" : "listado.mercadolibre." + s;
        return "https://" + host + "/" + Uri.EscapeDataString(words.Replace(' ', '-')) + (cheapest.Checked ? "_OrderId_PRICE_NoIndex_True" : "");
    }

    async Task<bool> StartBrowser()
    {
        try
        {
            var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MLReader");
            await web.EnsureCoreWebView2Async(await CoreWebView2Environment.CreateAsync(null, data));
            return true;
        }
        catch (Exception ex)
        {
            search.Enabled = false;
            problem = T("Could not open the internal browser (Microsoft Edge WebView2)", "No se pudo abrir el navegador interno (WebView2 de Microsoft Edge)");
            if (!Unattended) MessageBox.Show(problem + "\n\n" + ex.Message, Text);
            return false;
        }
    }

    async Task Search()
    {
        var filter = new TitleFilter(query.Text);
        if (filter.Empty || web.CoreWebView2 == null) return;
        cancel = false;
        search.Enabled = false;
        stop.Enabled = true;
        all.Clear();
        pagesRead = 0;
        Fill();
        string end = null;
        try
        {
            var searches = filter.Searches();
            for (int b = 0; b < searches.Count && !cancel && end == null; b++)
            {
                var url = SearchUrl(searches[b]);
                for (int n = 1; n <= pages.Value && url != "" && !cancel; n++)
                {
                    Status(T($"Reading \"{searches[b]}\", page {n}", $"Leyendo \"{searches[b]}\", página {n}"));
                    var p = await Read(url);
                    if (p == null)
                    {
                        if (!cancel) end = lastStatus >= 400
                            ? T($"Mercado Libre rejected the page (error {lastStatus}). Try again later.", $"Mercado Libre rechazó la página (error {lastStatus}). Probá más tarde.")
                            : askedSomething
                                ? T("Mercado Libre asked for a verification or a login, or its page changed.", "Mercado Libre pidió verificación o iniciar sesión, o cambió su página.")
                                : T("Nothing was read from the page.", "No se pudo leer la página.");
                        break;
                    }
                    pagesRead++;
                    foreach (var it in p.items) if (!all.ContainsKey(it.Key)) all.Add(it.Key, it);
                    Fill();
                    url = p.next == url ? "" : p.next ?? "";
                    if (url != "" || b + 1 < searches.Count) await Task.Delay(2500); // no rush: be gentle with the site
                }
            }
        }
        catch (Exception ex) { end = "Error: " + ex.Message; }
        if (IsDisposed) return;
        search.Enabled = true;
        stop.Enabled = false;
        problem = end ?? "";
        Fill();
        Status((end + "  " + Summary()).Trim());
    }

    /// Opens the page and waits for the results. If the site asks for a verification or a login, waits for the person to do it.
    async Task<PageData> Read(string url)
    {
        var ready = new TaskCompletionSource<bool>();
        void Done(object s, CoreWebView2NavigationCompletedEventArgs e) { lastStatus = e.HttpStatusCode; ready.TrySetResult(true); }
        askedSomething = false;
        web.CoreWebView2.NavigationCompleted += Done;
        try
        {
            web.CoreWebView2.Navigate(url);
            await Task.WhenAny(ready.Task, Task.Delay(30000));
            var clock = Stopwatch.StartNew();
            while (!cancel)
            {
                var json = await web.CoreWebView2.ExecuteScriptAsync(js);
                var p = json == "null" ? null : Json().Deserialize<PageData>(json);
                if (p != null && (p.items.Count > 0 || p.empty)) return p;
                if (lastStatus >= 400 && clock.Elapsed.TotalSeconds > 3) return null;
                if (clock.Elapsed.TotalSeconds > (Unattended ? 15 : 180)) { askedSomething = true; return null; }
                if (clock.Elapsed.TotalSeconds > 6)
                    Status(T("Mercado Libre is asking for something (verification or login). Do it on the right and the search goes on, or press Stop.",
                             "Mercado Libre pide algo (verificación o iniciar sesión). Resolvelo a la derecha y sigo solo, o apretá Detener."));
                await Task.Delay(1000);
            }
            return null;
        }
        finally { web.CoreWebView2.NavigationCompleted -= Done; }
    }

    void Fill()
    {
        var filter = new TitleFilter(query.Text);
        table.Rows.Clear();
        foreach (var x in all.Values.Select(i => new { i, ok = filter.Matches(i.title) })
            .Where(x => x.ok || discarded.Checked).OrderByDescending(x => x.ok).ThenBy(x => x.i.Price ?? decimal.MaxValue))
        {
            int f = table.Rows.Add(x.i.title, x.i.currency, x.i.Price, x.i.freeShipping ? T("Free", "Gratis") : "");
            table.Rows[f].Tag = x.i;
            if (!x.ok) table.Rows[f].DefaultCellStyle.ForeColor = Color.Gray;
        }
        if (all.Count > 0) Status(Summary());
    }

    string Summary()
    {
        var filter = new TitleFilter(query.Text);
        int ok = all.Values.Count(i => filter.Matches(i.title));
        return T($"{ok} match out of {all.Count} listings read in {pagesRead} page(s).", $"{ok} coinciden de {all.Count} publicaciones leídas en {pagesRead} página(s).");
    }

    static JavaScriptSerializer Json() => new JavaScriptSerializer { MaxJsonLength = int.MaxValue };

    void Status(string t)
    {
        status.Text = t;
        if (job != null) try { File.WriteAllText(job.output + ".progress", t, new UTF8Encoding(false)); } catch (IOException) { }
    }

    /// Field names are the ones in docs/PROTOCOL.md.
    void SaveJob()
    {
        var filter = new TitleFilter(query.Text);
        var json = Json().Serialize(new
        {
            aviso = problem,
            items = all.Values.Select(i => new { titulo = i.title, precio = i.Price, moneda = i.currency, i.link, envioGratis = i.freeShipping, ok = filter.Matches(i.title) })
        });
        File.WriteAllText(job.output + ".tmp", json, new UTF8Encoding(false));
        File.Move(job.output + ".tmp", job.output);
    }

    void Export()
    {
        using (var d = new SaveFileDialog { Filter = "CSV (*.csv)|*.csv", FileName = "mercadolibre.csv" })
            if (d.ShowDialog(this) == DialogResult.OK)
                try { SaveCsv(d.FileName); Status(T("Saved to ", "Guardado en ") + d.FileName); }
                catch (IOException ex) { MessageBox.Show(ex.Message, Text); }
    }

    void SaveCsv(string path)
    {
        var sep = CultureInfo.CurrentCulture.TextInfo.ListSeparator;
        // A quote before = + - @ so Excel does not take a title as a formula
        string C(string s) => "\"" + (Regex.IsMatch(s ?? "", @"^[=+\-@]") ? "'" : "") + (s ?? "").Replace("\"", "\"\"") + "\"";
        var sb = new StringBuilder(string.Join(sep, T("Name", "Nombre"), T("Currency", "Moneda"), T("Price", "Precio"), T("Shipping", "Envío"), "Link") + "\r\n");
        foreach (DataGridViewRow r in table.Rows)
        {
            var i = (Item)r.Tag;
            sb.Append(string.Join(sep, C(i.title), C(i.currency), C(i.Price?.ToString("0.00")), C(i.freeShipping ? T("Free", "Gratis") : ""), C(i.link))).Append("\r\n");
        }
        File.WriteAllText(path, sb.ToString(), new UTF8Encoding(true));
    }

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.Run(new MainWindow(args));
    }
}
