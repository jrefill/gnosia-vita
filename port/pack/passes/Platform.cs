// The offline player: no store and no Windows device libraries. All edits apply to copies in the build workspace.
using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Platform
{
    const string Tag = "OFFLINE";

    public static int Run(ModuleDefinition module, List<string> log, List<string> errors)
    {
        var changed = new HashSet<MethodDefinition>();
        if (module.Assembly.Name.Name == "Assembly-CSharp")
        {
            // The game quits when Steam isn't there. The console has none, so the store is always "ready" and does nothing.
            foreach (string name in new[] { "Awake", "OnEnable", "OnDestroy", "Update" })
                PlatformStubs.StubMethod(module, "System.Void SteamManager::" + name + "()", Tag, changed, log, errors);
            Answer(module, "SteamManager", "get_Initialized", true, changed);
            PlatformStubs.StubMethod(module, "System.Void systemService.trophy.GameLogManager::SteamInit()", Tag, changed, log, errors);
            PlatformStubs.StubMethod(module, "System.Void systemService.trophy.GameLogManager::UnlockSteamAchievement(System.String)", Tag, changed, log, errors);
            // The game's finalizers touch Unity objects and lists that may be gone. Unity ignores what they throw; here it
            // would end the program. The game calls its MyFinalize methods itself, so nothing needs them.
            foreach (var type in AssemblyRefs.AllTypes(module.Types).ToArray())
                foreach (var f in type.Methods.Where(m => m.Name == "Finalize" && m.IsVirtual && m.Parameters.Count == 0).ToArray())
                {
                    type.Methods.Remove(f);
                    log.Add(Tag + " no finalizer " + type.FullName);
                }
            int calls = 0;
            foreach (var m in AssemblyRefs.AllTypes(module.Types).SelectMany(t => t.Methods).Where(m => m.HasBody))
                foreach (var i in m.Body.Instructions)
                {
                    var target = i.Operand as MethodReference;
                    if (target == null || target.FullName != "System.Boolean Steamworks.SteamAPI::RestartAppIfNecessary(Steamworks.AppId_t)") continue;
                    if (m.DeclaringType.FullName == "SteamManager") continue;
                    // AppId_t is on the stack: drop it and answer "no restart needed".
                    i.OpCode = OpCodes.Pop; i.Operand = null;
                    m.Body.GetILProcessor().InsertAfter(i, Instruction.Create(OpCodes.Ldc_I4_0));
                    changed.Add(m); calls++;
                    break;
                }
            if (calls != 1) errors.Add(Tag + " expected one RestartAppIfNecessary outside SteamManager, found " + calls);
            Controls(module, changed, errors);
        }
        if (module.Assembly.Name.Name == "Assembly-CSharp-firstpass")
        {
            // Steamworks.NET throws when its client is missing; its natives below all answer 0.
            PlatformStubs.StubMethod(module, "System.Void Steamworks.InteropHelp::TestIfAvailableClient()", Tag, changed, log, errors);
            PlatformStubs.StubMethod(module, "System.Void Steamworks.InteropHelp::TestIfAvailableGameServer()", Tag, changed, log, errors);
            // Unions that overlap a reference with numbers can't be compiled; only the removed natives read them.
            foreach (var type in AssemblyRefs.AllTypes(module.Types).Where(t => t.FullName.StartsWith("Steamworks.") && t.IsExplicitLayout &&
                                                                               t.Fields.Any(f => !f.IsStatic && !f.FieldType.IsValueType)))
            {
                type.IsSequentialLayout = true;
                foreach (var f in type.Fields) f.Offset = -1;
                log.Add(Tag + " plain layout " + type.FullName);
            }
            foreach (string name in new[] { "Awake", "Start", "Update", "OnDestroy", "OnDisable", "OnEnable" })
            {
                var type = module.GetType("GalaxyManager");
                if (type != null && type.Methods.Any(m => m.Name == name && m.Parameters.Count == 0))
                    PlatformStubs.StubMethod(module, "System.Void GalaxyManager::" + name + "()", Tag, changed, log, errors);
            }
        }
        if (module.Assembly.Name.Name == "Unity.TextMeshPro")
        {
            // Text fields use the system's on-screen keyboard where there is a touch screen (Unity asks for a phone).
            var touch = module.GetMemberReferences().OfType<MethodReference>().First(m => m.DeclaringType.FullName == "UnityEngine.Input");
            var supported = new MethodReference("get_touchSupported", module.TypeSystem.Boolean, touch.DeclaringType);
            int asked = 0;
            foreach (var m in AssemblyRefs.AllTypes(module.Types).SelectMany(t => t.Methods).Where(m => m.HasBody))
                foreach (var i in m.Body.Instructions)
                {
                    var target = i.Operand as MethodReference;
                    if (target == null || target.FullName != "System.Boolean UnityEngine.TouchScreenKeyboard::get_isSupported()") continue;
                    i.Operand = supported;
                    changed.Add(m); asked++;
                }
            // On Windows they would hide that keyboard, and its text line, by themselves.
            Answer(module, "TMPro.TMP_InputField", "get_shouldHideSoftKeyboard", false, changed);
            Answer(module, "TMPro.TMP_InputField", "get_shouldHideMobileInput", false, changed);
            if (asked == 0) errors.Add(Tag + " no text field asks for an on-screen keyboard");
        }
        if (module.Assembly.Name.Name == "Rewired_Core")
        {
            // Read keyboard, mouse and pads through Unity's Input, not Windows' own device libraries.
            Answer(module, "Rewired.Data.ConfigVars", "DoesPlatformUseFallback", true, changed);
            Answer(module, "Rewired.Data.ConfigVars", "DoesPlatformUseSDL2", false, changed);
        }
        // GnosiaCompat.Net.KeptBytes keeps the save key: right only while the save encryption alone derives bytes.
        foreach (var m in AssemblyRefs.AllTypes(module.Types).SelectMany(t => t.Methods).Where(m => m.HasBody))
        {
            int derives = m.Body.Instructions.Count(i => i.Operand is MethodReference && ((MethodReference)i.Operand).FullName ==
                                                         "System.Byte[] System.Security.Cryptography.DeriveBytes::GetBytes(System.Int32)");
            if (derives != 0 && (derives != 2 || m.DeclaringType.FullName != "systemService.saveData.Encryptor"))
                errors.Add(Tag + " " + m.FullName + " derives bytes " + derives + " times");
        }
        int natives = 0;
        foreach (var method in AssemblyRefs.AllTypes(module.Types).SelectMany(t => t.Methods).Where(m => m.IsPInvokeImpl))
        {
            method.PInvokeInfo = null;
            method.IsPInvokeImpl = false;
            method.ImplAttributes = MethodImplAttributes.IL | MethodImplAttributes.Managed;
            string why = PlatformStubs.Stub(method);
            if (why == null) { changed.Add(method); natives++; }
            else errors.Add(Tag + " " + method.FullName + ": " + why);
        }
        log.Add(Tag + " " + natives + " native imports answer 0");
        PlatformStubs.CheckStacks(changed, Tag, errors);
        return changed.Count;
    }

    /// The game's own controller mode, always: a touch still works, but doesn't bring the keyboard's pictures back.
    static void Controls(ModuleDefinition module, ISet<MethodDefinition> changed, List<string> errors)
    {
        int reads = 0;
        foreach (var m in AssemblyRefs.AllTypes(module.Types).SelectMany(t => t.Methods).Where(m => m.HasBody))
            foreach (var i in m.Body.Instructions.ToArray())
            {
                var field = i.Operand as FieldReference;
                if (i.OpCode != OpCodes.Ldfld || field.FullName != "System.Int32 gnosia.GameData::pf_uiMode") continue;
                i.OpCode = OpCodes.Pop; i.Operand = null;
                m.Body.GetILProcessor().InsertAfter(i, Instruction.Create(OpCodes.Ldc_I4_1));
                changed.Add(m); reads++;
            }
        if (reads == 0) errors.Add(Tag + " nothing reads pf_uiMode");
        const string context = "sce.SampleUtil.Input.ControllerContext";
        Answer(module, context, "GetUseContorollerChange", false, changed);  // it would load the same pictures again

        // The name field needs Unity's event system, which the controller mode turns off: on while the field is open.
        var pad = module.GetType(context);
        var events = pad.Fields.Single(f => f.Name == "eventSystem");
        var mode = pad.Fields.Single(f => f.Name == "mode");
        var enable = pad.Methods.Where(m => m.HasBody).SelectMany(m => m.Body.Instructions).Select(i => i.Operand).OfType<MethodReference>()
                        .First(m => m.FullName == "System.Void UnityEngine.Behaviour::set_enabled(System.Boolean)");
        var update = module.GetType("application.TakashiSetScreen").Methods.Single(m => m.Name == "MyUpdate");
        var il = update.Body.GetILProcessor();
        int opened = 0, closed = 0;
        foreach (var i in update.Body.Instructions.ToArray())
        {
            var target = i.Operand as MethodReference;
            if (target == null) continue;
            if (target.FullName == "System.Void UnityEngine.UI.Selectable::Select()")
            {
                foreach (var add in new[] { Instruction.Create(OpCodes.Ldarg_2), Instruction.Create(OpCodes.Ldfld, events),
                                            Instruction.Create(OpCodes.Ldc_I4_1), Instruction.Create(OpCodes.Callvirt, enable) }) il.InsertBefore(i, add);
                opened++;
            }
            var field = i.Previous == null || i.Previous.Previous == null || i.Previous.Previous.Previous == null
                ? null : i.Previous.Previous.Previous.Operand as FieldReference;
            if (target.Name == "SetActive" && i.Previous.OpCode == OpCodes.Ldc_I4_0 && field != null && field.Name == "inputField")
            {
                var after = i;
                foreach (var add in new[] { Instruction.Create(OpCodes.Ldarg_2), Instruction.Create(OpCodes.Ldfld, events),
                                            Instruction.Create(OpCodes.Ldarg_2), Instruction.Create(OpCodes.Ldfld, mode),
                                            Instruction.Create(OpCodes.Ldc_I4_0), Instruction.Create(OpCodes.Cgt_Un),
                                            Instruction.Create(OpCodes.Callvirt, enable) }) { il.InsertAfter(after, add); after = add; }
                closed++;
            }
        }
        changed.Add(update);
        if (opened != 1 || closed != 2) errors.Add(Tag + " the name field: opened at " + opened + ", closed at " + closed + " places");
    }

    static void Answer(ModuleDefinition module, string type, string name, bool value, ISet<MethodDefinition> changed)
    {
        var method = module.GetType(type).Methods.Single(m => m.Name == name);
        method.Body = new MethodBody(method);
        var il = method.Body.GetILProcessor();
        il.Emit(value ? OpCodes.Ldc_I4_1 : OpCodes.Ldc_I4_0);
        il.Emit(OpCodes.Ret);
        changed.Add(method);
    }
}
