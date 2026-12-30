// The game's achievements go to GnosiaCompat.Trophies: each as the game reports it, and those a loaded save proves. Runs after Redirect, which
// adds the reference to GnosiaCompat.
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Trophies
{
    public static int Run(ModuleDefinition module, List<string> log, List<string> errors)
    {
        var holder = new TypeReference("GnosiaCompat", "Trophies", module, module.AssemblyReferences.First(r => r.Name == "GnosiaCompat"));
        var types = module.TypeSystem;
        var unlock = new MethodReference("Unlock", types.Void, holder); unlock.Parameters.Add(new ParameterDefinition(types.Int32));
        var seen = new MethodReference("Seen", types.Void, holder);
        foreach (var t in new[] { types.UInt64, types.Boolean, types.Boolean }) seen.Parameters.Add(new ParameterDefinition(t));

        var whole = new MethodReference("Whole", types.Void, holder);
        foreach (var t in new[] { types.Int32, types.UInt64, types.Int32 }) whole.Parameters.Add(new ParameterDefinition(t));

        var check = module.GetType("systemService.trophy.GameLogManager").Methods.Single(m => m.Name == "CheckTrophy");
        check.Body = new MethodBody(check);
        var il = check.Body.GetILProcessor();
        il.Emit(OpCodes.Ldarg_1); il.Emit(OpCodes.Call, unlock); il.Emit(OpCodes.Ret);

        // bool SaveDataManager.Proven(bool loaded): LoadSlot asks it last, outside its own catch. Each character's notes are bits, as many as
        // Data.Chara says; the first character is the player, whose bits are the 19 skills.
        var manager = module.GetType("systemService.saveData.SaveDataManager");
        var data = module.GetType("gnosia.Data"); var game = module.GetType("gnosia.GameData"); var chara = module.GetType("gnosia.Data/CharaData");
        FieldReference gd = data.Fields.Single(f => f.Name == "gd"), all = data.Fields.Single(f => f.Name == "Chara");
        var image = game.Fields.Single(f => f.Name == "baseData"); var saved = manager.NestedTypes.Single(t => t.Name == "SaveDataFileImage").Fields;
        var made = new MethodDefinition("Proven", MethodAttributes.Private | MethodAttributes.Static | MethodAttributes.HideBySig, types.Boolean);
        made.Parameters.Add(new ParameterDefinition("loaded", ParameterAttributes.None, types.Boolean));
        il = made.Body.GetILProcessor();
        var end = Instruction.Create(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldarg_0); il.Emit(OpCodes.Brfalse, end);
        for (int id = 0; id <= 14; id++)
        {
            il.Emit(OpCodes.Ldc_I4, id == 0 ? 20 : id);
            il.Emit(OpCodes.Ldsfld, gd); il.Emit(OpCodes.Ldfld, image); il.Emit(OpCodes.Ldfld, saved.Single(f => f.Name == "s_chara_all_flg")); il.Emit(OpCodes.Ldc_I4, id); il.Emit(OpCodes.Ldelem_I8);
            if (id == 0) il.Emit(OpCodes.Ldc_I4, 19);
            else { il.Emit(OpCodes.Ldsfld, all); il.Emit(OpCodes.Ldc_I4, id); il.Emit(OpCodes.Ldelema, chara); il.Emit(OpCodes.Ldfld, chara.Fields.Single(f => f.Name == "d_tokkiNum")); }
            il.Emit(OpCodes.Call, whole);
        }
        il.Emit(OpCodes.Ldsfld, gd); il.Emit(OpCodes.Ldfld, image); il.Emit(OpCodes.Ldfld, saved.Single(f => f.Name == "sce_all_flg"));
        foreach (var name in new[] { "pf_clearNormal", "pf_cleared" }) { il.Emit(OpCodes.Ldsfld, gd); il.Emit(OpCodes.Ldfld, game.Fields.Single(f => f.Name == name)); }
        il.Emit(OpCodes.Call, seen); il.Append(end); il.Emit(OpCodes.Ret);
        manager.Methods.Add(made);

        var load = manager.Methods.Single(m => m.Name == "LoadSlot");
        var last = load.Body.Instructions.Last();
        if (last.OpCode != OpCodes.Ret || last.Previous.OpCode != OpCodes.Ldloc_0) { errors.Add("TROPHIES LoadSlot ends otherwise"); return 0; }
        load.Body.GetILProcessor().InsertBefore(last, Instruction.Create(OpCodes.Call, made));
        log.Add("TROPHIES the game's achievements and LoadSlot");
        return 3;
    }
}
