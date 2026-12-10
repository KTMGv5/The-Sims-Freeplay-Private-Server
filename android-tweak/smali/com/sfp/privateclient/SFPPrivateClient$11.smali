.class Lcom/sfp/privateclient/SFPPrivateClient$11;
.super Ljava/lang/Object;
.implements Landroid/content/DialogInterface$OnDismissListener;

.field final mDlg:Landroid/app/Dialog;

.method constructor <init>(Landroid/app/Dialog;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$11;->mDlg:Landroid/app/Dialog;
    return-void
.end method

.method public onDismiss(Landroid/content/DialogInterface;)V
    .locals 2

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sActiveDialog:Landroid/app/Dialog;
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$11;->mDlg:Landroid/app/Dialog;
    if-ne v0, v1, :cond_chk_login
    const/4 v0, 0x0
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sActiveDialog:Landroid/app/Dialog;
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sActiveServerInput:Landroid/widget/EditText;

    :cond_chk_login
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v0
    if-nez v0, :cond_done
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->cancelPendingLogins()V

    :cond_done
    return-void
.end method
