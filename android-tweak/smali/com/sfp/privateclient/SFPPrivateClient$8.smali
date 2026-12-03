.class Lcom/sfp/privateclient/SFPPrivateClient$8;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mAct:Landroid/app/Activity;

.method constructor <init>(Landroid/app/Activity;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$8;->mAct:Landroid/app/Activity;
    return-void
.end method

.method public run()V
    .locals 1

    iget-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$8;->mAct:Landroid/app/Activity;
    if-eqz v0, :cond_done
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->showControlPanel(Landroid/app/Activity;)V

    :cond_done
    return-void
.end method
