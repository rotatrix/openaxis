using System;
using System.Collections.Generic;

namespace OpenAxis.Client
{
    public sealed class ViewportBounds : Msg
    {
        public override string Type => "viewport.bounds";
        public long? GestureId { get; set; }
        public Dictionary<string, object>? Bounds { get; set; }

        private static Dictionary<string, object> Map(object value, string name) =>
            value is IDictionary<string, object> map ? new Dictionary<string, object>(map) : throw new ArgumentException(name + " must be a map");

        internal static Dictionary<string, object> NormalizeValue(object value)
        {
            var map = Map(value, "viewport.bounds");
            var raw = MsgUtil.Req(map, "bounds", "viewport.bounds");
            if (raw == null) return new Dictionary<string, object> { { "bounds", null! } };
            var bounds = Map(raw, "bounds");
            var rect = Map(MsgUtil.Req(bounds, "rect", "bounds"), "bounds.rect");
            var result = new Dictionary<string, object> {
                { "coordinate_space", MsgUtil.String(MsgUtil.Req(bounds, "coordinate_space", "bounds"), "bounds.coordinate_space") },
                { "rect", new Dictionary<string, object> {
                    { "x", MsgUtil.Finite(MsgUtil.Req(rect, "x", "rect"), "rect.x") },
                    { "y", MsgUtil.Finite(MsgUtil.Req(rect, "y", "rect"), "rect.y") },
                    { "width", MsgUtil.Positive(MsgUtil.Req(rect, "width", "rect"), "rect.width") },
                    { "height", MsgUtil.Positive(MsgUtil.Req(rect, "height", "rect"), "rect.height") }
                } }
            };
            if (bounds.TryGetValue("window", out var rawWindow)) {
                var window = Map(rawWindow, "bounds.window");
                result["window"] = new Dictionary<string, object> {
                    { "kind", MsgUtil.String(MsgUtil.Req(window, "kind", "window"), "window.kind") },
                    { "id", MsgUtil.String(MsgUtil.Req(window, "id", "window"), "window.id") }
                };
                var reference = (Dictionary<string, object>)result["window"];
                var kind = (string)reference["kind"];
                var id = (string)reference["id"];
                var maximum = kind == "win32-hwnd" ? "18446744073709551615" : kind == "x11-xid" || kind == "macos-window-number" ? "4294967295" : null;
                if (maximum != null) {
                    foreach (var digit in id) if (digit < '0' || digit > '9') throw new ArgumentException("window.id must be unsigned decimal");
                    if (id[0] == '0' || id.Length > maximum.Length || (id.Length == maximum.Length && string.CompareOrdinal(id, maximum) > 0))
                        throw new ArgumentException("window.id is outside its native range or not canonical");
                }
            }
            return new Dictionary<string, object> { { "bounds", result } };
        }

        public override Dictionary<string, object> Pack()
        {
            var result = NormalizeValue(new Dictionary<string, object> { { "bounds", Bounds! } });
            result["type"] = Type;
            if (GestureId.HasValue) result["gesture_id"] = MsgUtil.LongInteger(GestureId.Value, "viewport.bounds.gesture_id");
            return result;
        }
        public static ViewportBounds Unpack(Dictionary<string, object> value) => new ViewportBounds {
            Bounds = (Dictionary<string, object>?)NormalizeValue(value)["bounds"],
            GestureId = value.TryGetValue("gesture_id", out var id) ? MsgUtil.LongInteger(id, "viewport.bounds.gesture_id") : (long?)null
        };
    }
}
