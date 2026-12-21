using System.Reflection;
using HarmonyLib;
using SPTarkov.Reflection.Patching;
using SPTarkov.Server.Core.Generators.Loot;
using SPTarkov.Server.Core.Models.Eft.Common;

namespace Fums.BetterLootTables.Server;

// Padlocked crates (Tarkov 1.3's, the padlock shot off to open them) and two kinds of weapon box never spawn empty.
//
// 1.x's supply crates roll no items at all far more often than they did: 21-23% on Woods, 10-17% on Lighthouse, up to
// 11% on Customs and Streets, about 1% in 4.1. It's a bug of live EFT's that SPT's loot data copies. Which crates have
// a padlock is in db/padlocks.json. The count table belongs to a kind of crate, and on most maps padlocked and plain
// crates are of one kind, so the fix is per crate. The long and the green square weapon box went the same way (20-32%
// empty on Customs, Factory, Interchange, Labs and Lighthouse, 0-5% in 4.1): all of those two kinds are covered.
// One that comes out empty is rolled again, by SPT's own code, until it holds something. That's a normal roll without
// its empty outcome: what it holds, and how much, keep their own odds, and every other container is left alone.
internal sealed class EmptyCrates : AbstractPatch
{
    private const int MaxRolls = 50;

    // lc_crate_weapon_long_lg, lc_crate_weapon_sqr_green
    internal static readonly HashSet<string> WeaponBoxes = ["5909d76c86f77471e53d2adf", "5909d89086f77472591234a0"];

    internal static HashSet<string> Padlocked = [];
    internal static bool FixWeaponBoxes;
    internal static HashSet<string> MapsOff = [];
    internal static int Rerolled;

    [ThreadStatic] private static bool _rolling;

    protected override MethodBase GetTargetMethod() => AccessTools.Method(typeof(LocationLootGenerator), "AddLootToContainer");

    [PatchPostfix]
    public static void Postfix(LocationLootGenerator __instance, MethodBase __originalMethod, object[] __args, ref StaticContainerData __result)
    {
        if (_rolling || !IsEmpty(__result.Template) || !Covers(__result.Template)
            || (__args[4] is string map && MapsOff.Contains(map.ToLowerInvariant())))
        {
            return;
        }

        _rolling = true;
        try
        {
            for (var i = 0; i < MaxRolls; i++)
            {
                if (__originalMethod.Invoke(__instance, __args) is StaticContainerData again && !IsEmpty(again.Template))
                {
                    __result = again;
                    Interlocked.Increment(ref Rerolled);
                    return;
                }
            }
        }
        finally
        {
            _rolling = false;
        }
    }

    private static bool Covers(SpawnpointTemplate? t) =>
        t is not null && ((t.Id is { } id && Padlocked.Contains(id)) || (FixWeaponBoxes && IsWeaponBox(t)));

    internal static bool IsWeaponBox(SpawnpointTemplate t) =>
        t.Items?.FirstOrDefault() is { } box && WeaponBoxes.Contains(box.Template.ToString());

    // only the crate itself, nothing in it
    internal static bool IsEmpty(SpawnpointTemplate? t) => t?.Items is not { } items || !items.Skip(1).Any();
}
