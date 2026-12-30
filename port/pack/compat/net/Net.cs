// .NET members the ahead-of-time compiler has no mapping for, or answers differently. passes/Redirect.cs sends the
// game's calls here.
using System;
using System.Collections.Generic;
using System.Reflection;

namespace GnosiaCompat
{
    public static class Net
    {
        public static string ToText(DateTime v, IFormatProvider p) { return v.ToString(p); }
        public static string ToText(decimal v, IFormatProvider p) { return v.ToString(p); }
        public static string ToText(double v, IFormatProvider p) { return v.ToString(p); }
        public static string ToText(float v, IFormatProvider p) { return v.ToString(p); }
        public static string ToText(int v, IFormatProvider p) { return v.ToString(p); }
        public static string ToText(long v, IFormatProvider p) { return v.ToString(p); }
        public static string ToText(ulong v, IFormatProvider p) { return v.ToString(p); }
        public static DateTime ToDate(string s, IFormatProvider p) { return s == null ? DateTime.MinValue : DateTime.Parse(s, p); }
        public static decimal ToDecimal(double d) { return new decimal(d); }
        // The compiler's Enum.GetValues(Type) returns object[]; Rewired casts the result to the enum's own array type.
        public static Array EnumValues(Type t) { return t.GetEnumValues(); }
        // Steam's language setting overrules the system's in the game. Without Steam the system's decides, in Steam's words.
        public static string GameLanguage() { return Choice.Name(SystemLanguage()); }
        public static string SystemLanguage()
        {
            switch (UnityEngine.Application.systemLanguage)
            {
                case UnityEngine.SystemLanguage.Japanese: return "japanese";
                case UnityEngine.SystemLanguage.Chinese:
                case UnityEngine.SystemLanguage.ChineseSimplified:
                case UnityEngine.SystemLanguage.ChineseTraditional: return "schinese";
                default: return "english";
            }
        }
        // The save encryption makes the same key and start value from the same password for every save and load, which takes
        // the Vita 0.7 s each time. Made once: a deriver's first GetBytes is the key, its second the start value. The
        // pass Platform checks that nothing else derives bytes.
        static readonly object derived = new object();
        static readonly byte[][] kept = new byte[2][];
        static System.Security.Cryptography.DeriveBytes deriver;
        static int asked;
        public static byte[] KeptBytes(System.Security.Cryptography.DeriveBytes d, int count)
        {
            lock (derived)
            {
                if (!ReferenceEquals(d, deriver)) { deriver = d; asked = 0; }
                if (asked >= kept.Length) return d.GetBytes(count);
                if (kept[asked] == null) kept[asked] = d.GetBytes(count);
                byte[] all = kept[asked++];
                if (all.Length != count) throw new InvalidOperationException("the save key's size changed");
                return (byte[])all.Clone();
            }
        }
        // For tests. GNOSIA_SCENARIOS=log writes the number of each scenario the game starts; numbers with commas between
        // start those first, one after another, whatever their conditions say:
        // peopleFlg, which characters have which role, says yes to all while such a scenario picks its people. Unset: the game's own choice.
        static bool asks, readIt;
        static int[] forced = new int[0];
        static int next, tries;
        static bool Asked()
        {
            if (readIt) return asks;
            readIt = true;
            string s = Environment.GetEnvironmentVariable("GNOSIA_SCENARIOS");
            if (string.IsNullOrEmpty(s)) return false;
            asks = true;
            UnityEngine.Debug.unityLogger.logEnabled = true;  // the game turns it off at its start, errors included
            if (s != "log") forced = Array.ConvertAll(s.Split(','), int.Parse);
            return true;
        }
        static ushort[] roles;
        public static bool ScenarioCanOpen(bool can, int number, ushort[] peopleFlg)
        {
            if (!Asked() || next >= forced.Length) return can;
            if (number != forced[next]) return false;
            if (roles == null) roles = (ushort[])peopleFlg.Clone();
            for (int i = 0; i < peopleFlg.Length; i++) peopleFlg[i] = 0x7fff;
            return true;
        }
        public static bool ScenarioOpened(bool opened, int number, ushort[] peopleFlg)
        {
            if (!Asked()) return opened;
            if (roles != null) roles.CopyTo(peopleFlg, 0);
            roles = null;
            bool own = next >= forced.Length || number != forced[next];
            UnityEngine.Debug.Log("[scenario] " + number + (opened ? " started" : " refused") + (own ? "" : " (forced)"));
            if (!own && (opened || ++tries == 3)) { next++; tries = 0; }
            return opened;
        }
        // Only native code, which the port removed, uses the size.
        public static int SizeOf(object o) { return 0; }
        // AppDomain.GetAssemblies() is empty there. Rewired searches the list for its own and the game's types.
        static readonly string[] Names = { "Assembly-CSharp", "Assembly-CSharp-firstpass", "Rewired_Core", "Rewired_Windows", "UnityEngine.UI", "Unity.TextMeshPro" };
        static Assembly[] assemblies;
        public static Assembly[] Assemblies(AppDomain d)
        {
            if (assemblies == null)
            {
                List<Assembly> found = new List<Assembly>();
                foreach (string n in Names)
                {
                    try { Assembly a = Assembly.Load(n); if (a != null) found.Add(a); }
                    catch (Exception e) { UnityEngine.Debug.LogWarning("[compat] no assembly " + n + ": " + e.Message); }
                }
                assemblies = found.ToArray();
            }
            return (Assembly[])assemblies.Clone();
        }
    }
}
