// Stand-in for Unity.ResourceManager: the one type the game uses. Loads are finished when they return.
namespace UnityEngine.ResourceManagement.AsyncOperations
{
    public struct AsyncOperationHandle<TObject>
    {
        TObject result;
        public AsyncOperationHandle(TObject value) { result = value; }
        public bool IsDone { get { return true; } }
        public TObject Result { get { return result; } }
    }
}
