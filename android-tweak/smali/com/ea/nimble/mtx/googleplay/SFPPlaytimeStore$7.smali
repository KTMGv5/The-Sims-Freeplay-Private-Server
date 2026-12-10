.class Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;
.super Ljava/lang/Object;
.implements Landroid/content/DialogInterface$OnDismissListener;

.field final mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
.field final mSku:Ljava/lang/String;

.method constructor <init>(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    iput-object p2, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;->mSku:Ljava/lang/String;
    return-void
.end method

.method public onDismiss(Landroid/content/DialogInterface;)V
    .locals 3

    sget-boolean v0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    if-eqz v0, :cond_done
    const/4 v0, 0x0
    sput-boolean v0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->sPurchaseInFlight:Z
    iget-object v0, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;->mCb:Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;
    iget-object v1, p0, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore$7;->mSku:Ljava/lang/String;
    const-string v2, "Purchase canceled."
    invoke-static {v0, v1, v2}, Lcom/ea/nimble/mtx/googleplay/SFPPlaytimeStore;->finishFailedPurchase(Lcom/ea/nimble/mtx/INimbleMTX$PurchaseTransactionCallback;Ljava/lang/String;Ljava/lang/String;)V

    :cond_done
    return-void
.end method
