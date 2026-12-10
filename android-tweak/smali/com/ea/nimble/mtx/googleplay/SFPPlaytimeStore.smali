.class public Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;
.super Ljava/lang/Object;

.field public static volatile sPurchaseInFlight:Z = false

.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public static priceCatalogItems(Ljava/util/List;Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;)V
    .locals 2

    if-eqz p0, :cond_empty
    invoke-interface {p0}, Ljava/util/List;->isEmpty()Z
    move-result v0
    if-eqz v0, :cond_run

    :cond_empty
    if-eqz p1, :cond_done
    const/4 v0, 0x0
    invoke-interface {p1, p0, v0}, Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;->onCatalogItemsRetrieved(Ljava/util/List;Ljava/lang/Exception;)V

    :cond_done
    return-void

    :cond_run
    new-instance v0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;
    invoke-direct {v0, p0, p1}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$1;-><init>(Ljava/util/List;Lcom/ea/nimble/mtx/googleplay/GooglePlay$CatalogItemCallback;)V
    new-instance v1, Ljava/lang/Thread;
    invoke-direct {v1, v0}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V
    invoke-virtual {v1}, Ljava/lang/Thread;->start()V
    return-void
.end method

.method public static purchaseItem(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;)Lcom/ea/nimble/Error;
    .locals 2

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    new-instance v1, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;
    invoke-direct {v1, p0, p1, p2}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$3;-><init>(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;)V
    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    const/4 v0, 0x0
    return-object v0
.end method

.method public static itemGranted(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/NimbleCatalogItem$ItemType;Lcom/ea/nimble/mtx/INimbleMTX$ItemGrantedCallback;)Lcom/ea/nimble/Error;
    .locals 4

    if-eqz p0, :cond_err
    if-eqz p1, :cond_err

    const/4 v0, 0x0
    monitor-enter p0
    :try_start_0
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mPendingTransactions:Ljava/util/HashMap;
    if-eqz v1, :cond_exit_sync
    invoke-virtual {v1, p1}, Ljava/util/HashMap;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;
    if-eqz v0, :cond_exit_sync

    sget-object v1, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;->COMPLETE:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mGooglePlayTransactionState:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object p3, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mItemGrantedCallback:Lcom/ea/nimble/mtx/INimbleMTX$ItemGrantedCallback;
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mPurchasedTransactions:Ljava/util/HashMap;
    if-eqz v1, :cond_exit_sync
    invoke-virtual {v1, p1, v0}, Ljava/util/HashMap;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    :cond_exit_sync
    monitor-exit p0
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0

    if-eqz v0, :cond_err
    if-eqz p3, :cond_ok
    invoke-interface {p3, v0}, Lcom/ea/nimble/mtx/INimbleMTX$ItemGrantedCallback;->itemGrantedComplete(Lcom/ea/nimble/mtx/NimbleMTXTransaction;)V

    :cond_ok
    const/4 v0, 0x0
    return-object v0

    :catchall_0
    move-exception v0
    :try_start_1
    monitor-exit p0
    :try_end_1
    .catchall {:try_start_1 .. :try_end_1} :catchall_0
    throw v0

    :cond_err
    new-instance v0, Lcom/ea/nimble/mtx/NimbleMTXError;
    sget-object v1, Lcom/ea/nimble/mtx/NimbleMTXError$Code;->UNRECOGNIZED_TRANSACTION_ID:Lcom/ea/nimble/mtx/NimbleMTXError$Code;
    const-string v2, "Unknown transaction id"
    invoke-direct {v0, v1, v2}, Lcom/ea/nimble/mtx/NimbleMTXError;-><init>(Lcom/ea/nimble/mtx/NimbleMTXError$Code;Ljava/lang/String;)V
    return-object v0
.end method

.method public static finalizeTransaction(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$FinalizeTransactionCallback;)Lcom/ea/nimble/Error;
    .locals 4

    if-eqz p0, :cond_err
    if-eqz p1, :cond_err

    const/4 v0, 0x0
    monitor-enter p0
    :try_start_0
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mPendingTransactions:Ljava/util/HashMap;
    if-eqz v1, :cond_chk_purch
    invoke-virtual {v1, p1}, Ljava/util/HashMap;->remove(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;

    :cond_chk_purch
    if-nez v0, :cond_found
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mPurchasedTransactions:Ljava/util/HashMap;
    if-eqz v1, :cond_found
    invoke-virtual {v1, p1}, Ljava/util/HashMap;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;

    :cond_found
    if-eqz v0, :cond_exit_sync
    sget-object v1, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;->COMPLETE:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mGooglePlayTransactionState:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object p2, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mFinalizeCallback:Lcom/ea/nimble/mtx/INimbleMTX$FinalizeTransactionCallback;

    :cond_exit_sync
    monitor-exit p0
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0

    if-eqz v0, :cond_err
    if-eqz p2, :cond_ok
    invoke-interface {p2, v0}, Lcom/ea/nimble/mtx/INimbleMTX$FinalizeTransactionCallback;->finalizeComplete(Lcom/ea/nimble/mtx/NimbleMTXTransaction;)V

    :cond_ok
    const/4 v0, 0x0
    return-object v0

    :catchall_0
    move-exception v0
    :try_start_1
    monitor-exit p0
    :try_end_1
    .catchall {:try_start_1 .. :try_end_1} :catchall_0
    throw v0

    :cond_err
    new-instance v0, Lcom/ea/nimble/mtx/NimbleMTXError;
    sget-object v1, Lcom/ea/nimble/mtx/NimbleMTXError$Code;->UNRECOGNIZED_TRANSACTION_ID:Lcom/ea/nimble/mtx/NimbleMTXError$Code;
    const-string v2, "Unknown transaction id"
    invoke-direct {v0, v1, v2}, Lcom/ea/nimble/mtx/NimbleMTXError;-><init>(Lcom/ea/nimble/mtx/NimbleMTXError$Code;Ljava/lang/String;)V
    return-object v0
.end method

.method public static finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    .locals 3

    if-nez p0, :cond_build
    return-void

    :cond_build
    new-instance v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;
    invoke-direct {v0}, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;-><init>()V
    const-string v1, "sfp-cancel"
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mTransactionId:Ljava/lang/String;
    if-nez p1, :cond_has_sku
    const-string p1, ""

    :cond_has_sku
    iput-object p1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mItemSku:Ljava/lang/String;
    new-instance v1, Ljava/util/Date;
    invoke-direct {v1}, Ljava/util/Date;-><init>()V
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mTimeStamp:Ljava/util/Date;
    sget-object v1, Lcom/ea/nimble/mtx/NimbleMTXTransaction$TransactionType;->PURCHASE:Lcom/ea/nimble/mtx/NimbleMTXTransaction$TransactionType;
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mTransactionType:Lcom/ea/nimble/mtx/NimbleMTXTransaction$TransactionType;
    sget-object v1, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;->COMPLETE:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mGooglePlayTransactionState:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object p0, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mPurchaseCallback:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;

    new-instance v1, Lcom/ea/nimble/mtx/NimbleMTXError;
    sget-object v2, Lcom/ea/nimble/mtx/NimbleMTXError$Code;->USER_CANCELED:Lcom/ea/nimble/mtx/NimbleMTXError$Code;
    invoke-direct {v1, v2, p2}, Lcom/ea/nimble/mtx/NimbleMTXError;-><init>(Lcom/ea/nimble/mtx/NimbleMTXError$Code;Ljava/lang/String;)V
    iput-object v1, v0, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mError:Ljava/lang/Exception;

    invoke-interface {p0, v0}, Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;->purchaseComplete(Lcom/ea/nimble/mtx/NimbleMTXTransaction;)V
    return-void
.end method
