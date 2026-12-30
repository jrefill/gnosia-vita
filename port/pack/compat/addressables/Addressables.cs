// Stand-in for Unity.Addressables. port/data.py lists what the bundles held under Resources as "aa/<label>/<name>".
using System;
using System.Collections.Generic;
using UnityEngine.ResourceManagement.AsyncOperations;

namespace UnityEngine.AddressableAssets
{
    public static class Addressables
    {
        public static AsyncOperationHandle<IList<TObject>> LoadAssetsAsync<TObject>(object key, Action<TObject> callback)
        {
            Object[] found = Resources.LoadAll("aa/" + key, typeof(TObject));
            List<TObject> list = new List<TObject>(found.Length);
            for (int i = 0; i < found.Length; i++)
            {
                TObject item = (TObject)(object)found[i];
                list.Add(item);
                if (callback != null) callback(item);
            }
            if (list.Count == 0) Debug.LogError("Addressables: nothing under " + key);
            return new AsyncOperationHandle<IList<TObject>>(list);
        }
    }
}
