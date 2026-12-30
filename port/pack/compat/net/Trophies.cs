// The game's achievements as the Vita's trophies, over Radical's SceNpTrophy runtime. passes/Trophies.cs sends the game's calls here. The numbers
// are the game's own, and port/trophies.py's. On the PC an unlocked trophy is only a line in the log.
using System.Runtime.CompilerServices;

namespace Radical
{
    public static class Trophy
    {
        [MethodImpl(MethodImplOptions.InternalCall)]
        public static extern bool Unlock(int trophyId);
    }
}

namespace GnosiaCompat
{
    public static class Trophies
    {
        const int GnosiaZero = 15, Ending = 16, TrueEnding = 17, AllPeople = 18, AllRoles = 19, Last = 26;

        // Radical drops repeats and what the console already has.
        public static void Unlock(int id)
        {
            if (id >= 1 && id <= Last) Radical.Trophy.Unlock(id);
        }

        // What a loaded save proves, so that one from the PC, or from before the port had trophies, brings it along. How a loop was won is not in it.
        // Whole: a character's notes, or the player's skills, with all the bits set that there are.
        public static void Whole(int id, ulong bits, int count)
        {
            ulong all = (1UL << count) - 1;
            if (count > 0 && (bits & all) == all) Unlock(id);
        }

        // seen: the game's own marks of the scenes behind the save; the others are its settings.
        public static void Seen(ulong seen, bool ending, bool trueEnding)
        {
            if ((seen & 1UL << 30) != 0) Unlock(GnosiaZero);
            if (ending) Unlock(Ending);
            if (trueEnding) Unlock(TrueEnding);
            if ((seen & 1UL << 20) != 0) Unlock(AllPeople);
            if ((seen & 1UL << 23) != 0) Unlock(AllRoles);
        }
    }
}
