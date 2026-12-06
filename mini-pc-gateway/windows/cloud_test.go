package main

import (
	bolt "go.etcd.io/bbolt"
	"testing"
)

func TestQueueDestination(t *testing.T) {
	for _, s := range []string{"http://example.org", "https://a@b", "https://host/path"} {
		if _, err := endpoint(s); err == nil {
			t.Fatal(s)
		}
	}
	db, err := openStore(t.TempDir() + "/queue")
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	if err = bindQueue(db, "A"); err != nil {
		t.Fatal(err)
	}
	if err = db.Update(func(tx *bolt.Tx) error { return tx.Bucket(pending).Put([]byte("1"), []byte("record")) }); err != nil {
		t.Fatal(err)
	}
	if bindQueue(db, "B") == nil || bindQueue(db, "A") != nil {
		t.Fatal("pending queue changed destination")
	}
}
