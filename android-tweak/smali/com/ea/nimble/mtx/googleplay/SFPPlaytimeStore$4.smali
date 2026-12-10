.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnClickListener;

.field final mDialog:Landroid/app/Dialog;
.field final mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
.field final mSku:Ljava/lang/String;
.field final mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
.field final mIsBuy:Z

.method constructor <init>(Landroid/app/Dialog;Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Z)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mDialog:Landroid/app/Dialog;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    iput-object p3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mSku:Ljava/lang/String;
    iput-object p4, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    iput-boolean p5, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mIsBuy:Z
    return-void
.end method

.method public onClick(Landroid/view/View;)V
    .locals 4

    :try_start_0
    iget-object v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mDialog:Landroid/app/Dialog;
    if-eqz v0, :cond_after_dismiss
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Landroid/app/Dialog;->setOnDismissListener(Landroid/content/DialogInterface$OnDismissListener;)V
    invoke-virtual {v0}, Landroid/app/Dialog;->dismiss()V
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    :cond_after_dismiss
    iget-boolean v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mIsBuy:Z
    if-nez v0, :cond_buy

    const/4 v0, 0x0
    sput-boolean v0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    iget-object v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mSku:Ljava/lang/String;
    const-string v2, "Purchase canceled."
    invoke-static {v0, v1, v2}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V
    return-void

    :cond_buy
    new-instance v0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mGp:Lcom/ea/nimble/mtx/googleplay/GooglePlay;
    iget-object v2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mSku:Ljava/lang/String;
    iget-object v3, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$4;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    invoke-direct {v0, v1, v2, v3}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$5;-><init>(Lcom/ea/nimble/mtx/googleplay/GooglePlay;Ljava/lang/String;Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;)V
    new-instance v1, Ljava/lang/Thread;
    invoke-direct {v1, v0}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V
    invoke-virtual {v1}, Ljava/lang/Thread;->start()V
    return-void
.end method
