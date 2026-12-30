// The language the player chose on the options screen, kept in language.txt beside the saves. Until one is chosen the game follows the system's.
using System;
using System.IO;

namespace GnosiaCompat
{
    public static class Choice
    {
        // In the order of the boxes on the options screen.
        static readonly string[] Names = { "english", "japanese", "schinese" };
        static string running;  // the language of this run: the game reads its texts and pictures once
        static int chosen = -1, opened = -1;  // -1: none

        static string FilePath { get { return UnityEngine.Application.persistentDataPath + "/language.txt"; } }

        public static string Name(string system)
        {
            if (running != null) return running;
            try { if (File.Exists(FilePath)) chosen = Array.IndexOf(Names, File.ReadAllText(FilePath).Trim()); }
            catch (Exception e) { UnityEngine.Debug.LogWarning("language.txt: " + e.Message); }
            return running = chosen >= 0 ? Names[chosen] : system;
        }

        /// The options screen opens: where the boxes' marks and rows are (port/language.py paints the boxes), and the box to mark.
        public static int Open(float[] x, float[] y)
        {
            x[0] = 558.675f; x[1] = 661.425f; x[2] = 746.925f; y[3] = 354.375f;
            opened = chosen;
            return Row(chosen);
        }

        static int Row(int choice) { return choice >= 0 ? choice : Array.IndexOf(Names, running); }

        /// Takes effect at the next start. The screen gives the first box back when the player leaves without confirming.
        public static void Choose(int row)
        {
            int now = row == Row(opened) ? opened : row;
            if (now == chosen) return;
            chosen = now;
            try { if (now < 0) File.Delete(FilePath); else File.WriteAllText(FilePath, Names[now]); }
            catch (Exception e) { UnityEngine.Debug.LogWarning("language.txt: " + e.Message); }
        }

        /// The rows without the fifth (display mode): from 4 down to 6, from 6 up to 4.
        public static int Skip(int to, int from) { return to != 5 ? to : from == 6 ? 4 : 6; }
    }
}
