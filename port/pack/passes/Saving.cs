// Sends the two slow steps of writing a save to GnosiaCompat.SaveText. Runs after Redirect, which adds the reference to GnosiaCompat.
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Saving
{
    public static int Run(ModuleDefinition module, List<string> log, List<string> errors)
    {
        var holder = new TypeReference("GnosiaCompat", "SaveText", module, module.AssemblyReferences.First(r => r.Name == "GnosiaCompat"));
        var save = module.GetType("systemService.saveData.SaveDataManager").Methods.Single(m => m.Name == "SaveGameData");
        int n = 0;
        foreach (var i in save.Body.Instructions)
        {
            var called = i.Operand as MethodReference;
            if (called == null) continue;
            string name = called.FullName == "System.String LitJson.JsonMapper::ToJson(System.Object)" ? "Write"
                        : called.FullName == "System.Byte[] systemService.saveData.GZipCompressor::Compress(System.Byte[])" ? "Pack" : null;
            if (name == null) continue;
            var to = new MethodReference(name, called.ReturnType, holder);
            to.Parameters.Add(new ParameterDefinition(called.Parameters[0].ParameterType));
            i.OpCode = OpCodes.Call;
            i.Operand = to;
            n++;
        }
        if (n != 4) errors.Add("SAVING " + n + " calls, not 4");
        log.Add("SAVING " + n + " calls");
        return n;
    }
}
