using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;

/// Syntax: every word is required; "a/b" accepts either; "-x" excludes.
class TitleFilter
{
    readonly List<string[]> required = new List<string[]>();
    readonly List<string> excluded = new List<string>();

    public TitleFilter(string query)
    {
        foreach (var part in query.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries))
        {
            if (part[0] == '-')
            {
                excluded.AddRange(Words(part));
                continue;
            }
            var options = part.Split('/').Select(o => string.Concat(Words(o))).Where(o => o != "").Distinct().ToArray();
            if (options.Length > 0) required.Add(options);
        }
    }

    public bool Empty => required.Count == 0;

    public bool Matches(string title)
    {
        var t = Words(title);
        return required.All(ops => ops.Any(o => Has(t, o))) && !excluded.Any(x => Has(t, x));
    }

    /// One search per combination of variants (6 at most).
    public List<string> Searches()
    {
        IEnumerable<string> r = new[] { "" };
        foreach (var ops in required)
            r = r.SelectMany(p => ops.Select(o => (p + " " + o).Trim())).ToList();
        return r.Take(6).ToList();
    }

    static bool Has(List<string> t, string word)
    {
        for (int i = 0; i < t.Count; i++)
        {
            if (Same(t[i], word)) return true;
            // "Qi Yi" or "Qi-Yi" also counts as "qiyi"
            if (i + 1 < t.Count && t[i].Length < word.Length && Same(t[i] + t[i + 1], word)) return true;
        }
        return false;
    }

    // By the start of the word ("cube" accepts "cubes"); numbers and 1-2 letter words must be exact
    static bool Same(string token, string word) =>
        word.Length <= 2 || word.All(char.IsDigit) ? token == word : token.StartsWith(word, StringComparison.Ordinal);

    static List<string> Words(string s)
    {
        var sb = new StringBuilder();
        foreach (var c in s.ToLowerInvariant().Normalize(NormalizationForm.FormD))
        {
            if (CharUnicodeInfo.GetUnicodeCategory(c) == UnicodeCategory.NonSpacingMark) continue;
            sb.Append(char.IsLetterOrDigit(c) ? c : ' ');
        }
        return sb.ToString().Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries).ToList();
    }
}
