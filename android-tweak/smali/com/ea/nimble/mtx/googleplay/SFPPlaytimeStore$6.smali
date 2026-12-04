.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
.field final mSku:Ljava/lang/String;
.field final mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
.field final mJson:Lorg/json/JSONObject;

.method constructor <init>(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Lorg/json/JSONObject;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mSku:Ljava/lang/String;
    iput-object p3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    iput-object p4, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mJson:Lorg/json/JSONObject;
    return-void
.end method

.method public run()V
    .locals 9

    const/4 v4, 0x0
    sput-boolean v4, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z

    iget-object v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mJson:Lorg/json/JSONObject;
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mSku:Ljava/lang/String;
    iget-object v2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v3

    const/4 v4, 0x0
    if-eqz v0, :cond_fail
    const-string v5, "ok"
    invoke-virtual {v0, v5, v4}, Lorg/json/JSONObject;->optBoolean(Ljava/lang/String;Z)Z
    move-result v4
    if-eqz v4, :cond_fail

    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->applyAccountJson(Lorg/json/JSONObject;)V

    new-instance v4, Ljava/lang/StringBuilder;
    const-string v5, "sfp-tx-"
    invoke-direct {v4, v5}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    const-string v5, "tx_id"
    const/4 v6, 0x1
    invoke-virtual {v0, v5, v6}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;I)I
    move-result v5
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v4

    new-instance v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;
    invoke-direct {v5}, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;-><init>()V
    iput-object v4, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mTransactionId:Ljava/lang/String;
    iput-object v1, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mItemSku:Ljava/lang/String;
    const-string v6, "cost"
    invoke-virtual {v0, v6}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;)I
    move-result v6
    int-to-float v6, v6
    iput v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mPriceDecimal:F
    const-string v6, "receipt_b64"
    invoke-virtual {v0, v6}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v6
    iput-object v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mReceipt:Ljava/lang/String;
    new-instance v6, Ljava/util/Date;
    invoke-direct {v6}, Ljava/util/Date;-><init>()V
    iput-object v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mTimeStamp:Ljava/util/Date;
    sget-object v6, Lcom/ea/nimble/mtx/NimbleMTXTransaction$TransactionType;->PURCHASE:Lcom/ea/nimble/mtx/NimbleMTXTransaction$TransactionType;
    iput-object v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mTransactionType:Lcom/ea/nimble/mtx/NimbleMTXTransaction$TransactionType;
    sget-object v6, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;->WAITING_FOR_GAME_TO_CONFIRM_ITEM_GRANT:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mGooglePlayTransactionState:Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction$GooglePlayTransactionState;
    iput-object v2, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mPurchaseCallback:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    const/4 v6, 0x1
    iput-boolean v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mIsRecorded:Z

    iget-object v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mAdditionalInfo:Ljava/util/Map;
    if-eqz v6, :cond_gp
    const-string v7, "orderId"
    invoke-interface {v6, v7, v4}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    const-string v7, "token"
    const-string v8, "receipt_token"
    invoke-virtual {v0, v8}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v8
    invoke-interface {v6, v7, v8}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    const-string v7, "receipt"
    iget-object v8, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mReceipt:Ljava/lang/String;
    invoke-interface {v6, v7, v8}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    :cond_gp
    iget-object v7, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    if-eqz v7, :cond_toast_ok
    iget-object v6, v7, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mCatalogItems:Ljava/util/HashMap;
    if-eqz v6, :cond_put_pending
    invoke-virtual {v6, v1}, Ljava/util/HashMap;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v6
    check-cast v6, Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;
    iput-object v6, v5, Lcom/ea/nimble/mtx/googleplay/GooglePlayTransaction;->mCatalogItem:Lcom/ea/nimble/mtx/googleplay/GooglePlayCatalogItem;

    :cond_put_pending
    iget-object v6, v7, Lcom/ea/nimble/mtx/googleplay/GooglePlay;->mPendingTransactions:Ljava/util/HashMap;
    if-eqz v6, :cond_toast_ok
    invoke-virtual {v6, v4, v5}, Ljava/util/HashMap;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    :cond_toast_ok
    if-eqz v3, :cond_cb_ok
    new-instance v6, Ljava/lang/StringBuilder;
    const-string v7, "Purchased! Balance: "
    invoke-direct {v6, v7}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget v7, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    invoke-virtual {v6, v7}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v7, " PT"
    invoke-virtual {v6, v7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v6}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v6
    const/4 v7, 0x0
    invoke-static {v3, v6, v7}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v6
    invoke-virtual {v6}, Landroid/widget/Toast;->show()V

    :cond_cb_ok
    if-eqz v2, :cond_done
    invoke-interface {v2, v5}, Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;->purchaseComplete(Lcom/ea/nimble/mtx/NimbleMTXTransaction;)V

    :cond_done
    return-void

    :cond_fail
    const-string v4, "Purchase failed"
    if-eqz v0, :cond_toast_err
    const-string v5, "message"
    invoke-virtual {v0, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_try_err
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_try_err
    move-object v4, v5
    goto :cond_toast_err

    :cond_try_err
    const-string v5, "error"
    invoke-virtual {v0, v5}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_toast_err
    invoke-virtual {v5}, Ljava/lang/String;->length()I
    move-result v6
    if-lez v6, :cond_toast_err
    move-object v4, v5

    :cond_toast_err
    if-eqz v3, :cond_cb_fail
    const/4 v5, 0x1
    invoke-static {v3, v4, v5}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v5
    invoke-virtual {v5}, Landroid/widget/Toast;->show()V

    :cond_cb_fail
    invoke-static {v2, v1, v4}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void
.end method
