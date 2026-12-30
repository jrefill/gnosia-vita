// Sends calls to members the ahead-of-time runtime lacks to GnosiaCompat.Net (compat/net). A replacement takes the
// same arguments; an instance method's object becomes the first one.
using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Redirect
{
    static readonly Dictionary<string, string> Map = new Dictionary<string, string>
    {
        { "System.String System.Convert::ToString(System.DateTime,System.IFormatProvider)", "ToText" },
        { "System.String System.Convert::ToString(System.Decimal,System.IFormatProvider)", "ToText" },
        { "System.String System.Convert::ToString(System.Double,System.IFormatProvider)", "ToText" },
        { "System.String System.Convert::ToString(System.Single,System.IFormatProvider)", "ToText" },
        { "System.String System.Convert::ToString(System.Int32,System.IFormatProvider)", "ToText" },
        { "System.String System.Convert::ToString(System.Int64,System.IFormatProvider)", "ToText" },
        { "System.String System.Convert::ToString(System.UInt64,System.IFormatProvider)", "ToText" },
        { "System.DateTime System.Convert::ToDateTime(System.String,System.IFormatProvider)", "ToDate" },
        { "System.Decimal System.Convert::ToDecimal(System.Double)", "ToDecimal" },
        { "System.Array System.Enum::GetValues(System.Type)", "EnumValues" },
        { "System.Int32 System.Runtime.InteropServices.Marshal::SizeOf(System.Object)", "SizeOf" },
        { "System.String Steamworks.SteamApps::GetCurrentGameLanguage()", "GameLanguage" },
        { "System.Reflection.Assembly[] System.AppDomain::GetAssemblies()", "Assemblies" },
        { "System.Byte[] System.Security.Cryptography.DeriveBytes::GetBytes(System.Int32)", "KeptBytes" },
    };

    public static int Run(ModuleDefinition module, List<string> log, List<string> errors)
    {
        var made = new Dictionary<string, MethodReference>();
        AssemblyNameReference scope = null;
        TypeReference holder = null;
        int n = 0;
        foreach (var method in AssemblyRefs.AllTypes(module.Types).SelectMany(t => t.Methods).Where(m => m.HasBody))
            foreach (var i in method.Body.Instructions)
            {
                var old = i.Operand as MethodReference;
                string name;
                if (old == null || !Map.TryGetValue(old.FullName, out name)) continue;
                if (i.OpCode != OpCodes.Call && i.OpCode != OpCodes.Callvirt)
                {
                    errors.Add("REDIRECT " + method.FullName + ": " + i.OpCode + " " + old.FullName);
                    continue;
                }
                if (scope == null)
                {
                    scope = new AssemblyNameReference("GnosiaCompat", new Version(0, 0, 0, 0));
                    module.AssemblyReferences.Add(scope);
                    holder = new TypeReference("GnosiaCompat", "Net", module, scope);
                }
                MethodReference to;
                if (!made.TryGetValue(old.FullName, out to))
                {
                    to = new MethodReference(name, old.ReturnType, holder);
                    if (old.HasThis) to.Parameters.Add(new ParameterDefinition(old.DeclaringType));
                    foreach (var p in old.Parameters) to.Parameters.Add(new ParameterDefinition(p.ParameterType));
                    made[old.FullName] = to;
                }
                i.OpCode = OpCodes.Call;
                i.Operand = to;
                n++;
                log.Add("REDIRECT " + method.FullName + " -> " + name);
            }
        return n;
    }
}
