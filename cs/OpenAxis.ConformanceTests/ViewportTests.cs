using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using OpenAxis.Navigation;

namespace OpenAxis.ConformanceTests
{
    internal static class ViewportTests
    {
        private static ViewportSample Capture(JsonElement fact)
        {
            var b = fact.GetProperty("bounds");
            if (b.ValueKind == JsonValueKind.Null) return Viewport.Clear();
            var r = b.GetProperty("rect");
            var rect = new ViewportRect(r.GetProperty("x").GetDouble(), r.GetProperty("y").GetDouble(),
                r.GetProperty("width").GetDouble(), r.GetProperty("height").GetDouble());
            ViewportWindow? window = b.TryGetProperty("window", out var w)
                ? new ViewportWindow(w.GetProperty("kind").GetString()!, w.GetProperty("id").GetString()!) : null;
            return b.GetProperty("coordinate_space").GetString() == "client-relative"
                ? Viewport.ClientRelative(rect, window) : Viewport.DesktopRelative(rect, window);
        }

        internal static int Run(string directory)
        {
            using var cases = JsonDocument.Parse(File.ReadAllText(Path.Combine(directory, "viewport-samples.json")));
            var seen = new HashSet<ViewportSample>();
            int checks = 0;
            foreach (var fact in cases.RootElement.GetProperty("valid").EnumerateArray())
            {
                var sample = Capture(fact);
                if (sample.Fact()["bounds"] is Dictionary<string, object> b)
                    ((Dictionary<string, object>)b["rect"])["width"] = -1;
                if (!JsonNode.DeepEquals(JsonNode.Parse(fact.GetRawText()), JsonSerializer.SerializeToNode(sample.Fact()))
                    || sample != Capture(fact) || !seen.Add(sample))
                    throw new Exception("Unexpected viewport sample " + fact);
                checks++;
            }
            foreach (var fact in cases.RootElement.GetProperty("invalid").EnumerateArray())
            {
                try { Capture(fact); }
                catch (ArgumentException) { checks++; continue; }
                throw new Exception("Invalid viewport accepted " + fact);
            }
            return checks;
        }
    }
}
