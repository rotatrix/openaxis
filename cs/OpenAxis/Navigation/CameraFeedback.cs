using OpenAxis.Geometry;
using OpenAxis.Client;

namespace OpenAxis.Navigation
{
    /// <summary>Adapter base for hosts including .NET Framework, with optional rendering.</summary>
    public abstract class NavigationAdapter : INavigationAdapter
    {
        public abstract object? CaptureContext();
        public abstract bool IsCurrent(object context);
        public abstract INavigationCapture BeginQuery(object context);
        public abstract NavigationWriteResult ApplyCamera(object context, CameraPoseValue desired, NavigationState? state, Vec3? pivot);
        public virtual void ShowPivot(object context, Vec3? point) { }
    }
}
