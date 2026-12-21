using System.Collections;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using JetBrains.Annotations;
using SPTarkov.DI.Annotations;
using SPTarkov.Server.Core.DI;
using SPTarkov.Server.Core.Generators.Loot;
using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Eft.Common;
using SPTarkov.Server.Core.Models.Spt.Tables;
using SPTarkov.Common.Models.Logging;
using SPTarkov.Server.Core.Utils;
using SPTarkov.Server.Core.Utils.Json;
using SysPath = System.IO.Path;

namespace Fums.BetterLootTables.Server;

// SPT 5.0's loot, sharpened with SPT 4.1's. 5.0's loot comes from about 410 raids a map, 4.1's from about 13,500:
// where BSG didn't change a spot or a container, 4.1's many raids set its chances, and items 5.0's few raids missed
// come back; where BSG did change it, 5.0's stays. tools/build_blend.py works this out ahead of time into each map's
// db/<map>/loose.lb.json and static.lb.json.
//
// At server start the mod points SPT's loot tables at those files in place of SPT's own looseLoot.json and
// staticLoot.json; SPT's files on disk are never touched. Nothing else is done and nothing is kept in memory: SPT
// reads a map's loot at each raid's start, as it always does (its loot tables don't cache), only now from
// BetterLootTables's file. loose.lb.json is a quarter of the size of SPT's looseLoot.json (its spots share one table of
// item trees), so a raid's start costs less than vanilla, not more.
//  - loose loot: every loose spot (its chance, items and item weights), with 4.1's spots that 5.0's raids would
//    hardly ever have seen, in areas that weren't reworked, on the end
//  - container loot: every container type's item weights (how many items a container holds stays 5.0's)
// Never changed: how many loose items a raid has, container spawn chances, forced and quest loot.
// SPT's own changes to the loot (its loot config, events) and any other mod's, made as transformers, still apply:
// the transformers on SPT's tables are moved onto BetterLootTables's, in the same order. If BetterLootTables's file can't be read
// at a raid's start, SPT's own file is used for that raid.
[Injectable(TypePriority = OnLoadOrder.PostLoad + 120), UsedImplicitly]
public class BetterLootTables(
    LocationTable locationTable,
    TemplateTable templateTable,
    JsonUtil jsonUtil,
    LocationLootGenerator lootGenerator,
    ISptLogger<BetterLootTables> logger)
    : IOnLoad
{
    internal sealed class Config
    {
        public bool looseLoot { get; set; } = true;
        public bool containerLoot { get; set; } = true;
        // padlocked crates are never empty (EmptyCrates)
        public bool fixEmptyPadlockedCrates { get; set; } = true;
        // containers that roll empty far more often than in 4.1 (supply crates, safes, drawers...): 4.1's empty share
        public bool fixEmptyContainers { get; set; } = true;
        // a map whose SPT loot files aren't the ones BetterLootTables was built from keeps SPT's own loot
        public bool checkSptData { get; set; } = true;
        // the long and the green square weapon boxes are never empty either
        public bool fixEmptyWeaponBoxes { get; set; } = true;
        // test aid: generates one map's raid loot (selfTestRuns times) at start, as a raid's start does, and logs how long it took
        public bool selfTestOnStart { get; set; } = false;
        public string selfTestMap { get; set; } = "tarkovstreets";
        public int selfTestRuns { get; set; } = 2;
        // map id -> "on" or "off"
        public Dictionary<string, string> maps { get; set; } = new();
    }

    // db/<map>/loose.lb.json: the raid's spot count and forced spots (5.0's own), one table of item trees (an item
    // with its children, root first), and each spot as SPT's spawnpoint without its items, with the numbers of its
    // trees and their weights
    public sealed class LooseFile
    {
        [JsonPropertyName("format")] public int Format { get; set; }
        [JsonPropertyName("count")] public SpawnpointCount? Count { get; set; }
        [JsonPropertyName("forced")] public List<Spawnpoint> Forced { get; set; } = [];
        [JsonPropertyName("trees")] public List<List<SptLootItem>> Trees { get; set; } = [];
        [JsonPropertyName("spots")] public List<LooseFileSpot> Spots { get; set; } = [];
    }

    public sealed class LooseFileSpot
    {
        [JsonPropertyName("spot")] public Spawnpoint? Spot { get; set; }
        [JsonPropertyName("t")] public List<int> Trees { get; set; } = [];
        [JsonPropertyName("w")] public List<double> Weights { get; set; } = [];
    }

    private const int LooseFormat = 2;

    private Config _cfg = new();
    private string _db = "";
    private readonly ConcurrentDictionary<string, bool> _logged = new();

    public Task OnLoadAsync(CancellationToken cancellationToken)
    {
        var dir = SysPath.GetDirectoryName(typeof(BetterLootTables).Assembly.Location)!;
        _db = SysPath.Combine(dir, "db");
        try
        {
            var configPath = SysPath.Combine(dir, "config.json");
            if (File.Exists(configPath))
            {
                _cfg = JsonSerializer.Deserialize<Config>(File.ReadAllText(configPath)) ?? new Config();
            }
        }
        catch (Exception e)
        {
            logger.Error($"[BetterLootTables] config.json is invalid, using defaults: {e.Message}");
        }

        var applied = new List<string>();
        var stale = new List<string>();
        var empty = new Dictionary<string, Dictionary<string, double>>();
        if (_cfg.fixEmptyContainers)
        {
            try
            {
                empty = JsonSerializer.Deserialize<Dictionary<string, Dictionary<string, double>>>(File.ReadAllText(SysPath.Combine(_db, "empty.json"))) ?? empty;
            }
            catch (Exception e)
            {
                logger.Error($"[BetterLootTables] the empty container fix is off: {e.Message}");
            }
        }

        foreach (var (name, location) in locationTable.GetDictionary())
        {
            // the dictionary's keys are property names (Factory4Day); the map id is its folder name
            var map = (location?.Base?.Id ?? name).ToLowerInvariant();
            if (location is null || !Directory.Exists(SysPath.Combine(_db, map)))
            {
                continue;
            }

            if (_cfg.maps.TryGetValue(map, out var mode) && mode.Equals("off", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            if (_cfg.checkSptData && !SameSptData(map))
            {
                stale.Add(map);
                continue;
            }

            var did = false;
            var loose = SysPath.Combine(_db, map, "loose.lb.json");
            if (_cfg.looseLoot && location.LooseLoot is { } oldLoose && File.Exists(loose))
            {
                location.LooseLoot = Swap(map, "loose loot", oldLoose, () => ReadLoose(loose));
                did = true;
            }

            var statics = SysPath.Combine(_db, map, "static.lb.json");
            if (_cfg.containerLoot && location.StaticLoot is { } oldStatic && File.Exists(statics))
            {
                var emptyHere = empty.GetValueOrDefault(map);
                location.StaticLoot = Swap(map, "container loot", oldStatic, () => ReadStatic(statics, emptyHere));
                did = true;
            }

            if (did)
            {
                applied.Add(map);
            }
        }

        logger.Success($"[BetterLootTables] 5.0 loot sharpened with 4.1's on {applied.Count} map(s): {string.Join(", ", applied)}");
        if (stale.Count > 0)
        {
            logger.Warning($"[BetterLootTables] SPT's loot data has changed since this BetterLootTables was built (an SPT update?): " +
                           $"{string.Join(", ", stale)} keep SPT's own loot. Update BetterLootTables, or set \"checkSptData\": false in its config.json to use it anyway.");
        }
        FixEmptyCrates();
        if (_cfg.selfTestOnStart)
        {
            SelfTest();
        }

        return Task.CompletedTask;
    }

    private void FixEmptyCrates()
    {
        if (!_cfg.fixEmptyPadlockedCrates && !_cfg.fixEmptyWeaponBoxes)
        {
            return;
        }

        try
        {
            if (_cfg.fixEmptyPadlockedCrates)
            {
                var byMap = JsonSerializer.Deserialize<Dictionary<string, List<string>>>(File.ReadAllText(SysPath.Combine(_db, "padlocks.json")))!;
                EmptyCrates.Padlocked = byMap.SelectMany(m => m.Value).ToHashSet();
            }

            EmptyCrates.FixWeaponBoxes = _cfg.fixEmptyWeaponBoxes;
            EmptyCrates.MapsOff = _cfg.maps.Where(m => m.Value.Equals("off", StringComparison.OrdinalIgnoreCase))
                .Select(m => m.Key.ToLowerInvariant()).ToHashSet();
            new EmptyCrates().Enable();
            logger.Success($"[BetterLootTables] never empty: {EmptyCrates.Padlocked.Count} padlocked crates{(_cfg.fixEmptyWeaponBoxes ? ", two kinds of weapon box" : "")}");
        }
        catch (Exception e)
        {
            logger.Error($"[BetterLootTables] the empty crate fix is off: {e.Message}");
        }
    }

    // A loot table that reads BetterLootTables's file where SPT's read its own, with SPT's table's transformers moved over in
    // order. If BetterLootTables's file fails, that raid reads SPT's own file instead (the raid still starts).
    private LazyLoad<T> Swap<T>(string map, string what, LazyLoad<T> old, Func<T> read) where T : class
    {
        var fields = typeof(LazyLoad<T>).GetFields(BindingFlags.Instance | BindingFlags.NonPublic);
        var sptRead = fields.FirstOrDefault(f => f.FieldType == typeof(Func<T>))?.GetValue(old) as Func<T>;
        var transformers = fields.FirstOrDefault(f => f.Name == "_lazyLoadTransformers")?.GetValue(old) as IEnumerable;
        var table = new LazyLoad<T>(() =>
        {
            try
            {
                return read();
            }
            catch (Exception e)
            {
                if (sptRead is null)
                {
                    throw;
                }

                Once($"{map}|{what}", $"[BetterLootTables] {map} {what}: BetterLootTables's file failed, SPT's own is used: {e.Message}");
                return sptRead();
            }
        }, false);
        foreach (var t in transformers?.Cast<Func<T?, T?>>() ?? [])
        {
            table.AddTransformer(t);
        }

        return table;
    }

    private bool Known(MongoId tpl) => templateTable.Items.ContainsKey(tpl);

    // db/<map>/source.json against SPT's own files: size, and sha256 of the first and last 64 KiB (as
    // tools/build_blend.py's fingerprint). A few small reads, nothing parsed. A map that can't be checked counts as changed.
    private bool SameSptData(string map)
    {
        try
        {
            var source = JsonSerializer.Deserialize<Dictionary<string, Fingerprint>>(File.ReadAllText(SysPath.Combine(_db, map, "source.json")))!;
            var spt = SysPath.Combine(AppContext.BaseDirectory, "SPT_Data", "database", "locations", map);
            foreach (var (file, want) in source)
            {
                var path = SysPath.Combine(spt, file + ".json");
                if (!File.Exists(path) || FingerprintOf(path) is not { } have || have.size != want.size || have.sha256 != want.sha256)
                {
                    return false;
                }
            }

            return source.Count > 0;
        }
        catch
        {
            return false;
        }
    }

    internal sealed class Fingerprint
    {
        public long size { get; set; }
        public string sha256 { get; set; } = "";
    }

    private const int FingerPart = 65536;

    private static Fingerprint FingerprintOf(string path)
    {
        using var f = File.OpenRead(path);
        var size = f.Length;
        var buffer = new byte[FingerPart * 2];
        var n = ReadUpTo(f, buffer, 0, (int)Math.Min(FingerPart, size));
        f.Seek(Math.Max(0, size - FingerPart), SeekOrigin.Begin);
        n += ReadUpTo(f, buffer, n, (int)Math.Min(FingerPart, size));
        return new Fingerprint { size = size, sha256 = Convert.ToHexStringLower(SHA256.HashData(buffer.AsSpan(0, n))) };
    }

    private static int ReadUpTo(Stream s, byte[] buffer, int at, int count)
    {
        var read = 0;
        while (read < count && s.Read(buffer, at + read, count - read) is var r and > 0)
        {
            read += r;
        }

        return read;
    }

    private void Once(string key, string message)
    {
        if (_logged.TryAdd(key, true))
        {
            logger.Error(message);
        }
    }

    // ---- loose loot ----------------------------------------------------------------

    // A raid's loose loot from loose.lb.json: each item tree is one set of objects, listed by every spot that has it
    // (SPT's generator copies a drawn item before changing it, so sharing is safe). A tree with an item the game
    // doesn't know is left out.
    private LooseLoot ReadLoose(string path)
    {
        var file = (LooseFile?)jsonUtil.DeserializeFromFile(path, typeof(LooseFile)) ?? throw new InvalidDataException("loose.lb.json is empty");
        if (file.Format != LooseFormat)
        {
            throw new InvalidDataException($"loose.lb.json is format {file.Format}, this BetterLootTables reads {LooseFormat}");
        }

        var trees = new List<SptLootItem>?[file.Trees.Count];
        var keys = new ComposedKey?[file.Trees.Count];
        for (var i = 0; i < trees.Length; i++)
        {
            var tree = file.Trees[i];
            if (tree.Count > 0 && tree.All(it => Known(it.Template)))
            {
                trees[i] = tree;
                keys[i] = new ComposedKey { Key = tree[0].ComposedKey ?? tree[0].Id.ToString() };
            }
        }

        var spots = new List<Spawnpoint>(file.Spots.Count);
        foreach (var s in file.Spots)
        {
            if (s.Spot?.Template is null)
            {
                continue;
            }

            var items = new List<SptLootItem>();
            var dist = new List<LooseLootItemDistribution>(s.Trees.Count);
            for (var k = 0; k < s.Trees.Count; k++)
            {
                if (trees[s.Trees[k]] is { } tree)
                {
                    items.AddRange(tree);
                    dist.Add(new LooseLootItemDistribution { ComposedKey = keys[s.Trees[k]], RelativeProbability = s.Weights[k] });
                }
            }

            if (dist.Count == 0)
            {
                continue;
            }

            s.Spot.Template.Items = items;
            s.Spot.Template.Root = items[0].Id.ToString();
            s.Spot.ItemDistribution = dist;
            spots.Add(s.Spot);
        }

        return new LooseLoot { SpawnpointCount = file.Count, SpawnpointsForced = file.Forced, Spawnpoints = spots };
    }

    // ---- containers ----------------------------------------------------------------

    // A raid's container loot from static.lb.json (SPT's own staticLoot.json format), without items the game doesn't know
    private Dictionary<MongoId, StaticLootDetails> ReadStatic(string path, Dictionary<string, double>? empty)
    {
        var sl = (Dictionary<MongoId, StaticLootDetails>?)jsonUtil.DeserializeFromFile(path, typeof(Dictionary<MongoId, StaticLootDetails>))
                 ?? throw new InvalidDataException("static.lb.json is empty");
        // the types that roll empty too often: their empty weight back to 4.1's share (db/empty.json)
        foreach (var (type, weight) in empty ?? [])
        {
            if (sl.TryGetValue(type, out var details) && details.ItemCountDistribution is { } counts)
            {
                details.ItemCountDistribution = weight > 0
                    ? counts.Select(c => c.Count == 0 ? new ItemCountDistribution { Count = 0, RelativeProbability = (float)weight } : c).ToList()
                    : counts.Where(c => c.Count != 0).ToList();
            }
        }

        foreach (var d in sl.Values)
        {
            if (d.ItemDistribution.Any(i => !Known(i.Tpl)))
            {
                d.ItemDistribution = d.ItemDistribution.Where(i => Known(i.Tpl)).ToList();
            }
        }

        return sl;
    }

    private HashSet<string> SelfTestEmptyTypes(string map)
    {
        try
        {
            var all = JsonSerializer.Deserialize<Dictionary<string, Dictionary<string, double>>>(File.ReadAllText(SysPath.Combine(_db, "empty.json")));
            return all?.GetValueOrDefault(map)?.Keys.ToHashSet() ?? [];
        }
        catch
        {
            return [];
        }
    }

    // ---- self-test -------------------------------------------------------------------

    // Generates one map's raid loot a few times, as a raid's start does (reading the map's loot file), and logs how long
    private void SelfTest()
    {
        var map = _cfg.selfTestMap.ToLowerInvariant();
        try
        {
            int locked = 0, empty = 0, boxes = 0, emptyBoxes = 0, fixedTypes = 0, fixedEmpty = 0, rounds = 0;
            var kinds = new HashSet<string>();
            var fixedSet = SelfTestEmptyTypes(map);
            for (var run = 1; run <= _cfg.selfTestRuns; run++)
            {
                var clock = Stopwatch.StartNew();
                var spawned = lootGenerator.GenerateLocationLoot(map);
                logger.Info($"[BetterLootTables] self-test {map}: raid loot {run} generated in {clock.ElapsedMilliseconds} ms, {spawned.Count} spawns");
                var crates = spawned.Where(s => s.Id is { } id && EmptyCrates.Padlocked.Contains(id)).ToList();
                locked += crates.Count;
                empty += crates.Count(EmptyCrates.IsEmpty);
                var guns = spawned.Where(EmptyCrates.IsWeaponBox).ToList();
                boxes += guns.Count;
                emptyBoxes += guns.Count(EmptyCrates.IsEmpty);
                var fixedHere = spawned.Where(s => s.Items?.FirstOrDefault() is { } c && fixedSet.Contains(c.Template.ToString())).ToList();
                fixedTypes += fixedHere.Count;
                fixedEmpty += fixedHere.Count(EmptyCrates.IsEmpty);
                foreach (var s in spawned)
                {
                    if (s.Items?.FirstOrDefault() is { } top && s.Items.Count() == 1 && templateTable.Items.TryGetValue(top.Template, out var t)
                        && t.Parent.ToString() == "5485a8684bdc2da71d8b4567")
                    {
                        rounds++;
                        kinds.Add(top.Template.ToString());
                    }
                }
            }

            logger.Info($"[BetterLootTables] self-test {map}: {locked} padlocked crates, {empty} empty, {boxes} weapon boxes, {emptyBoxes} empty, {EmptyCrates.Rerolled} rolled again");
            logger.Info($"[BetterLootTables] self-test {map}: {fixedTypes} containers of the {fixedSet.Count} kinds the empty fix covers, {fixedEmpty} empty; {rounds} loose rounds of {kinds.Count} kinds");

            logger.Info($"[BetterLootTables] self-test {map} done: server memory {GC.GetTotalMemory(true) / 1048576} MB, " +
                        $"working set {Process.GetCurrentProcess().WorkingSet64 / 1048576} MB");
        }
        catch (Exception e)
        {
            logger.Error($"[BetterLootTables] self-test {map} failed: {e}");
        }
    }
}
