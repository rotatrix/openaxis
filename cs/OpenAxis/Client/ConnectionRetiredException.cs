using System;
using System.IO;
namespace OpenAxis.Client
{
    internal sealed class ConnectionRetiredException : IOException
    {
        internal ConnectionRetiredException(string message, Exception? inner = null) : base(message, inner) { }
    }
}
