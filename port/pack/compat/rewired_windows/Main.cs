// Stand-in for Rewired_Windows: no Windows device libraries. passes/Platform.cs has Rewired_Core read Unity's Input.
namespace Rewired.Utils.Platforms.Windows
{
    public static class Main
    {
        public static object GetPlatformInitializer() { return null; }
    }
}
