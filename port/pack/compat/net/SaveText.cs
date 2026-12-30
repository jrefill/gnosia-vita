// The game writes a save twice, to its slot and as the autosave, and each time turned it into text (0.18 s on the Vita) and
// packed that (0.05 s) on the game's thread. passes/Saving.cs sends both steps here: the same text, made directly, and packed once.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using ICSharpCode.SharpZipLib.GZip;

namespace GnosiaCompat
{
    public static class SaveText
    {
        static char[] text = new char[128 * 1024];
        static int n;
        static readonly char[] digits = new char[20];
        static readonly Dictionary<Type, FieldInfo[]> fields = new Dictionary<Type, FieldInfo[]>();

        // As LitJson's JsonMapper.ToJson writes the game's SaveDataFileImage: whole numbers, strings, and arrays and structs of them.
        public static string Write(object save)
        {
            n = 0;
            Value(save);
            return new string(text, 0, n);
        }

        static void Put(char c)
        {
            if (n == text.Length) Array.Resize(ref text, n * 2);
            text[n++] = c;
        }
        static void Put(string s) { for (int i = 0; i < s.Length; i++) Put(s[i]); }
        static void Number(ulong v)
        {
            int k = 0;
            do { digits[k++] = (char)('0' + (int)(v % 10)); v /= 10; } while (v != 0);
            while (k > 0) Put(digits[--k]);
        }
        static void Number(uint v)
        {
            int k = 0;
            do { digits[k++] = (char)('0' + v % 10); v /= 10; } while (v != 0);
            while (k > 0) Put(digits[--k]);
        }
        static void Number(int v)
        {
            if (v < 0) { Put('-'); Number((uint)-(long)v); }
            else Number((uint)v);
        }
        static void Quoted(string s)
        {
            Put('"');
            foreach (char c in s)
                switch (c)
                {
                    case '\n': Put("\\n"); break;
                    case '\r': Put("\\r"); break;
                    case '\t': Put("\\t"); break;
                    case '\f': Put("\\f"); break;
                    case '\b': Put("\\b"); break;
                    case '"': case '\\': Put('\\'); Put(c); break;
                    default:
                        if (c >= 32 && c <= 126) { Put(c); break; }
                        Put("\\u");
                        for (int shift = 12; shift >= 0; shift -= 4) Put("0123456789ABCDEF"[(c >> shift) & 15]);
                        break;
                }
            Put('"');
        }

        static void Value(object v)
        {
            if (v == null) { Put("null"); return; }
            Type t = v.GetType();
            if (t.IsArray)
            {
                // By the exact type: uint[] also passes for an int[].
                Put('[');
                if (t == typeof(byte[])) { byte[] a = (byte[])v; for (int i = 0; i < a.Length; i++) { if (i > 0) Put(','); Number((uint)a[i]); } }
                else if (t == typeof(ushort[])) { ushort[] a = (ushort[])v; for (int i = 0; i < a.Length; i++) { if (i > 0) Put(','); Number((uint)a[i]); } }
                else if (t == typeof(uint[])) { uint[] a = (uint[])v; for (int i = 0; i < a.Length; i++) { if (i > 0) Put(','); Number(a[i]); } }
                else if (t == typeof(int[])) { int[] a = (int[])v; for (int i = 0; i < a.Length; i++) { if (i > 0) Put(','); Number(a[i]); } }
                else if (t == typeof(ulong[])) { ulong[] a = (ulong[])v; for (int i = 0; i < a.Length; i++) { if (i > 0) Put(','); Number(a[i]); } }
                else { Array a = (Array)v; for (int i = 0; i < a.Length; i++) { if (i > 0) Put(','); Value(a.GetValue(i)); } }
                Put(']');
            }
            else if (t == typeof(string)) Quoted((string)v);
            else if (t == typeof(byte)) Number((uint)(byte)v);
            else if (t == typeof(ushort)) Number((uint)(ushort)v);
            else if (t == typeof(uint)) Number((uint)v);
            else if (t == typeof(int)) Number((int)v);
            else if (t == typeof(ulong)) Number((ulong)v);
            else if (t.IsPrimitive || t.IsEnum) throw new NotSupportedException("a save with a " + t.Name);
            else
            {
                FieldInfo[] own;
                if (!fields.TryGetValue(t, out own)) fields[t] = own = t.GetFields(BindingFlags.Public | BindingFlags.Instance);
                Put('{');
                for (int i = 0; i < own.Length; i++)
                {
                    if (i > 0) Put(',');
                    Quoted(own[i].Name); Put(':'); Value(own[i].GetValue(v));
                }
                Put('}');
            }
        }

        static byte[] lastPlain, lastPacked;
        public static byte[] Pack(byte[] plain)
        {
            if (lastPlain != null && lastPlain.Length == plain.Length)
            {
                int i = 0;
                while (i < plain.Length && plain[i] == lastPlain[i]) i++;
                if (i == plain.Length) return lastPacked;
            }
            using (MemoryStream packed = new MemoryStream())
            {
                using (GZipOutputStream zip = new GZipOutputStream(packed))
                {
                    zip.SetLevel(1);
                    zip.Write(plain, 0, plain.Length);
                }
                lastPacked = packed.ToArray();
            }
            lastPlain = plain;
            return lastPacked;
        }
    }
}
