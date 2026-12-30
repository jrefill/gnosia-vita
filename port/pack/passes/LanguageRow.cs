// The options screen: "Screen Resolution" becomes the choice of language (GnosiaCompat.Choice), "Display Mode" goes. The pictures' labels are
// repainted by port/language.py. Runs after Redirect, which adds the reference to GnosiaCompat.
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class LanguageRow
{
    public static int Run(ModuleDefinition module, List<string> log, List<string> errors)
    {
        var holder = new TypeReference("GnosiaCompat", "Choice", module, module.AssemblyReferences.First(r => r.Name == "GnosiaCompat"));
        var number = module.TypeSystem.Int32;
        var floats = new ArrayType(module.TypeSystem.Single);
        var open = new MethodReference("Open", number, holder); open.Parameters.Add(new ParameterDefinition(floats)); open.Parameters.Add(new ParameterDefinition(floats));
        var choose = new MethodReference("Choose", module.TypeSystem.Void, holder); choose.Parameters.Add(new ParameterDefinition(number));
        var skip = new MethodReference("Skip", number, holder); skip.Parameters.Add(new ParameterDefinition(number)); skip.Parameters.Add(new ParameterDefinition(number));
        var screen = module.GetType("application.GameMenuOptionScreen");
        var data = screen.Fields.Single(f => f.Name == "mydata");
        var x = screen.Fields.Single(f => f.Name == "ButtonResoX"); var y = screen.Fields.Single(f => f.Name == "ButtonY");
        var target = screen.Fields.Single(f => f.Name == "selectTgt");
        var size = module.GetType("gnosia.GameData").Fields.Single(f => f.Name == "pf_windowSize");
        int n = 0;

        // The row's value, wherever the game sets it, is the language; it no longer sets the window's size.
        var set = screen.Methods.Single(m => m.Name == "SetWindowSize");
        set.Body = new MethodBody(set);
        var il = set.Body.GetILProcessor();
        il.Emit(OpCodes.Ldarg_0); il.Emit(OpCodes.Ldfld, data); il.Emit(OpCodes.Ldfld, size); il.Emit(OpCodes.Call, choose); il.Emit(OpCodes.Ret);
        foreach (var i in Body(module, "systemService.saveData.SaveDataManager", "MakePrefData", out il))
        {
            var called = i.Operand as MethodReference;
            if (called == null || called.FullName != "System.Void UnityEngine.Screen::SetResolution(System.Int32,System.Int32,System.Boolean)") continue;
            i.OpCode = OpCodes.Pop; i.Operand = null;
            il.InsertAfter(i, Instruction.Create(OpCodes.Pop)); il.InsertAfter(i, Instruction.Create(OpCodes.Pop));
            n++;
        }

        // The screen opens on the chosen language, without the display mode's mark.
        bool mark = false;
        foreach (var i in Body(module, screen.FullName, "InitializeGlm", out il))
        {
            var field = i.Operand as FieldReference;
            if (i.OpCode == OpCodes.Stfld && field.Name == "mydata")
            {
                var after = i;
                foreach (var add in new[] { Instruction.Create(OpCodes.Ldarg_0), Instruction.Create(OpCodes.Ldfld, data), Instruction.Create(OpCodes.Ldarg_0),
                                            Instruction.Create(OpCodes.Ldfld, x), Instruction.Create(OpCodes.Ldarg_0), Instruction.Create(OpCodes.Ldfld, y), Instruction.Create(OpCodes.Call, open),
                                            Instruction.Create(OpCodes.Stfld, size) }) { il.InsertAfter(after, add); after = add; }
                n++;
            }
            if (i.OpCode == OpCodes.Ldc_I4) mark = (int)i.Operand == 600;
            var called = i.Operand as MethodReference;
            if (mark && called != null && called.Name == "SetVisible" && i.Previous.OpCode == OpCodes.Ldc_I4_1) { i.Previous.OpCode = OpCodes.Ldc_I4_0; n++; }
        }

        // Up and down pass the display mode's row by. The language's row takes its place, the cursor a little to the left.
        foreach (var name in new[] { "MyUpdate", "SelectTarget" })
        {
            foreach (var i in Body(module, screen.FullName, name, out il))
            {
                var field = i.Operand as FieldReference;
                if (name == "MyUpdate" && i.OpCode == OpCodes.Stfld && field.Name == "selectTgt")
                {
                    il.InsertBefore(i, Instruction.Create(OpCodes.Ldarg_0)); il.InsertBefore(i, Instruction.Create(OpCodes.Ldfld, target)); il.InsertBefore(i, Instruction.Create(OpCodes.Call, skip));
                    n++;
                }
                if (i.OpCode == OpCodes.Ldc_R4 && (float)i.Operand == 436.425f) { i.Operand = 345f; i.Previous.Operand = 526.75f; n++; }
            }
        }

        // The touch areas: none for the display mode, and one for each language's box and name.
        var areas = new Dictionary<string, float[]> {
            { "btnWinMode Full", new[] { 0f, 0, 0, 1, 133, -106 } }, { "btnWinMode Win", new[] { 0f, 0, 0, 1, 307, -106 } },
            { "btnWinSize 0", new[] { 132f, 45, 0, 1, 99, -100 } }, { "btnWinSize 1", new[] { 110f, 45, 0, 1, 236, -100 } }, { "btnWinSize 2", new[] { 126f, 45, 0, 1, 350, -100 } } };
        float[] area = null; int k = 0;
        foreach (var i in Body(module, screen.FullName, "EventButtonInit", out il))
        {
            if (i.OpCode == OpCodes.Ldstr) { areas.TryGetValue((string)i.Operand, out area); k = 0; if (area != null) n++; }
            if (i.OpCode == OpCodes.Ldc_R4 && area != null) i.Operand = area[k++];
        }
        if (n != 13) errors.Add("LANGUAGE " + n + " changes, not 13");
        log.Add("LANGUAGE " + n + " changes");
        return n;
    }

    static Instruction[] Body(ModuleDefinition module, string type, string name, out ILProcessor il)
    {
        var method = module.GetType(type).Methods.Single(m => m.Name == name);
        il = method.Body.GetILProcessor();
        return method.Body.Instructions.ToArray();
    }
}
