.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mItems:Ljava/util/List;
.field final mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;

.method constructor <init>(Ljava/util/List;Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mItems:Ljava/util/List;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
    return-void
.end method

.method public run()V
    .locals 3

    iget-object v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
    if-eqz v0, :cond_done
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mItems:Ljava/util/List;
    const/4 v2, 0x0
    invoke-interface {v0, v1, v2}, Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;->onCatalogItemsRetrieved(Ljava/util/List;Ljava/lang/Exception;)V

    :cond_done
    return-void
.end method
