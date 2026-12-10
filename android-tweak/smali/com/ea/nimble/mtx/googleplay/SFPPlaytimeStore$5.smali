.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
.field final mSku:Ljava/lang/String;
.field final mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;

.method constructor <init>(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mSku:Ljava/lang/String;
    iput-object p3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    return-void
.end method

.method public run()V
    .locals 5

    const/4 v0, 0x0
    :try_start_0
    new-instance v1, Lorg/json/JSONObject;
    invoke-direct {v1}, Lorg/json/JSONObject;-><init>()V
    const-string v2, "token"
    sget-object v3, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;
    invoke-virtual {v1, v2, v3}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;
    const-string v2, "product_id"
    iget-object v3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mSku:Ljava/lang/String;
    invoke-virtual {v1, v2, v3}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    const-string v2, "/private/store/purchase"
    const-string v3, "POST"
    invoke-static {v2, v3, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->httpJson(Ljava/lang/String;Ljava/lang/String;Lorg/json/JSONObject;)Lorg/json/JSONObject;
    move-result-object v0
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    new-instance v2, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;
    iget-object v3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    iget-object v4, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mSku:Ljava/lang/String;
    iget-object p0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    invoke-direct {v2, v3, v4, p0, v0}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$6;-><init>(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Lorg/json/JSONObject;)V
    invoke-virtual {v1, v2}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    return-void
.end method
