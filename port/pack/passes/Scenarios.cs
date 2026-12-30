// For tests: every scenario the game may start next passes through GnosiaCompat.Net, which only does something when
// GNOSIA_SCENARIOS is set (tools/scenarios.py). Runs after Redirect, which adds the reference to GnosiaCompat.
using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Scenarios
{
    public static int Run(ModuleDefinition module, List<string> log, List<string> errors)
    {
        var scope = module.AssemblyReferences.First(r => r.Name == "GnosiaCompat");
        var holder = new TypeReference("GnosiaCompat", "Net", module, scope);
        var pick = AssemblyRefs.AllTypes(module.Types).Where(t => t.FullName.StartsWith("gnosia.ScenarioEngineObj/<SelScenario>")).SelectMany(t => t.Methods).Single(m => m.Name == "MoveNext");
        var il = pick.Body.GetILProcessor();
        // The method grows, and a short jump reaches 127 bytes only.
        var far = typeof(OpCodes).GetFields().Select(f => (OpCode)f.GetValue(null)).Where(o => o.OperandType == OperandType.InlineBrTarget).ToDictionary(o => o.Name);
        foreach (var i in pick.Body.Instructions.Where(i => i.OpCode.OperandType == OperandType.ShortInlineBrTarget))
            i.OpCode = far[i.OpCode.Name.Substring(0, i.OpCode.Name.Length - 2)];
        var data = module.GetType("gnosia.Data").Fields.Single(f => f.Name == "gd");
        var flags = module.GetType("gnosia.GameData").Fields.Single(f => f.Name == "peopleFlg");
        int n = 0;
        foreach (var i in pick.Body.Instructions.ToArray())
        {
            var called = i.Operand as MethodReference;
            if (called == null || called.DeclaringType.FullName != "gnosia.ScenarioContents" || (called.Name != "CanOpen" && called.Name != "Open")) continue;
            var number = i.Previous.Previous.Previous;  // Data.Scenario[number].Open(ref Data.gd)
            if (number.OpCode != OpCodes.Ldloc_S) { errors.Add("SCENARIOS an unknown call at " + i); continue; }
            var to = new MethodReference(called.Name == "Open" ? "ScenarioOpened" : "ScenarioCanOpen", module.TypeSystem.Boolean, holder);
            to.Parameters.Add(new ParameterDefinition(module.TypeSystem.Boolean));
            to.Parameters.Add(new ParameterDefinition(module.TypeSystem.Int32));
            to.Parameters.Add(new ParameterDefinition(flags.FieldType));
            var after = i;
            foreach (var add in new[] { Instruction.Create(OpCodes.Ldloc_S, (VariableDefinition)number.Operand), Instruction.Create(OpCodes.Ldsfld, data),
                                        Instruction.Create(OpCodes.Ldfld, flags), Instruction.Create(OpCodes.Call, to) }) { il.InsertAfter(after, add); after = add; }
            n++;
        }
        if (n != 3) errors.Add("SCENARIOS " + n + " calls, not 3");
        log.Add("SCENARIOS " + n + " calls");
        return n;
    }
}
