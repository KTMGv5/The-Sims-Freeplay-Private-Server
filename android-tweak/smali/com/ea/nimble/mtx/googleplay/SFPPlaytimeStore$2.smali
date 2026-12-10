.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mItems:Ljava/util/List;
.field final mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
.field final mErr:Ljava/lang/Exception;

.method constructor <init>(Ljava/util/List;Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;Ljava/lang/Exception;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mItems:Ljava/util/List;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
    iput-object p3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mErr:Ljava/lang/Exception;
    return-void
.end method

.method public run()V
    .locals 3

    iget-object v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mCb:Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;
    if-eqz v0, :cond_done
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mItems:Ljava/util/List;
    iget-object v2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$2;->mErr:Ljava/lang/Exception;
    invoke-interface {v0, v1, v2}, Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;->onCatalogItemsRetrieved(Ljava/util/List;Ljava/lang/Exception;)V

    :cond_done
    return-void
.end method
