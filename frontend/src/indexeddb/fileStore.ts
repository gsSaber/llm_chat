const DB_NAME = "llm-chat-files";
const DB_VERSION = 2;
const STORE = "files";

export interface StoredFileMeta {
  fileId: string;
  conversationId: string;
  name: string;
  size: number;
  totalChunks: number;
  uploadedChunks: number[];
  status: "pending" | "uploading" | "ready";
  data: ArrayBuffer | null;
}

function openDB(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = (event) => {
      const db = request.result;
      let store: IDBObjectStore;
      if (event.oldVersion < 1 || !db.objectStoreNames.contains(STORE)) {
        store = db.createObjectStore(STORE, { keyPath: "fileId" });
      } else {
        store = request.transaction!.objectStore(STORE);
      }
      if (event.oldVersion < 2 && !store.indexNames.contains("conversationId")) {
        store.createIndex("conversationId", "conversationId", { unique: false });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function transact<T>(mode: IDBTransactionMode, handler: (store: IDBObjectStore) => IDBRequest<T> | T): Promise<T> {
  const db = await openDB();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const store = tx.objectStore(STORE);
    let requestResult: IDBRequest<T> | T;
    try {
      requestResult = handler(store);
    } catch (err) {
      reject(err);
      return;
    }
    if (requestResult instanceof IDBRequest) {
      requestResult.onsuccess = () => resolve(requestResult.result);
      requestResult.onerror = () => reject(requestResult.error);
    } else {
      resolve(requestResult);
    }
    tx.oncomplete = () => db.close();
    tx.onerror = () => reject(tx.error ?? new Error("IndexedDB transaction failed"));
  });
}

export async function saveFile(meta: StoredFileMeta): Promise<void> {
  await transact("readwrite", (store) => store.put(meta));
}

export async function updateFile(fileId: string, patch: Partial<StoredFileMeta>): Promise<void> {
  const current = await getFile(fileId);
  if (!current) return;
  const next: StoredFileMeta = { ...current, ...patch };
  await saveFile(next);
}

export async function getFile(fileId: string): Promise<StoredFileMeta | undefined> {
  return transact("readonly", (store) => store.get(fileId)) as Promise<StoredFileMeta | undefined>;
}

export async function listFiles(conversationId: string): Promise<StoredFileMeta[]> {
  const records = (await transact("readonly", (store) => {
    if (store.indexNames.contains("conversationId")) {
      return store.index("conversationId").getAll(conversationId);
    }
    return store.getAll();
  })) as StoredFileMeta[];
  return records.filter((item) => item.conversationId === conversationId);
}

export async function deleteFile(fileId: string): Promise<void> {
  await transact("readwrite", (store) => store.delete(fileId));
}
