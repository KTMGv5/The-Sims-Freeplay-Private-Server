/*
 * SFPQuickTownPlugin.m — Reference Dynamic iOS Plugin for The Sims FreePlay v5.26.1 Private Server.
 *
 * Installed into `/Library/Application Support/SFPPlugins/SFPQuickTownPlugin.dylib`
 * and loaded dynamically at launch by `SFPPrivateCore.dylib` (`dlopen` + crash-strike guard).
 * Zero hard dyld dependency on `SFPPrivateCore.dylib` — discovers `SFPAddonHost` at runtime.
 */

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#import "../SFPAddonAPI.h"
#import "../SFPTheme.h"

static SFPAddonHost *SFPQTGetHost(void) {
    Class cls = NSClassFromString(@"SFPAddonHost");
    if (cls && [cls respondsToSelector:@selector(shared)]) {
        return (SFPAddonHost *)[cls performSelector:@selector(shared)];
    }
    return nil;
}

@interface SFPQuickTownPlugin : NSObject <SFPAddonPanelDelegate> {
@private
    BOOL _attached;
    SFPAddonHost *_host;
    UILabel *_infoLabel;
}
+ (instancetype)shared;
- (void)attachIfReady:(SFPAddonHost *)candidate;
@end

@implementation SFPQuickTownPlugin

+ (instancetype)shared {
    static SFPQuickTownPlugin *inst = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        inst = [[SFPQuickTownPlugin alloc] init];
    });
    return inst;
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
    [_host release]; _host = nil;
    [_infoLabel release]; _infoLabel = nil;
    [super dealloc];
}

- (void)onCoreDidInit:(NSNotification *)note {
    SFPAddonHost *h = [note.object isKindOfClass:NSClassFromString(@"SFPAddonHost")] ? (SFPAddonHost *)note.object : nil;
    [self attachIfReady:h];
}

- (void)attachIfReady:(SFPAddonHost *)candidate {
    @synchronized (self) {
        if (_attached) return;
        SFPAddonHost *h = candidate ?: SFPQTGetHost();
        if (!h) return;
        _attached = YES;
        _host = [h retain];
    }
    [_host registerAddonPanelDelegate:self];
    NSLog(@"[SFPQuickTownPlugin] Registered v%s with SFPAddonHost.", SFP_TWEAK_VERSION);
}

#pragma mark - SFPAddonPanelDelegate

- (NSString *)addonDisplayName {
    return @"QuickTown HUD";
}

- (NSString *)addonStatusLine {
    SFPAddonHost *h = _host ?: SFPQTGetHost();
    NSString *role = h ? [[h userRole] uppercaseString] : @"PLAYER";
    return [NSString stringWithFormat:@"QuickTown (%@)", role];
}

- (NSString *)sfpPluginIdentifier {
    return @"com.sfp.plugin.quicktown";
}

- (NSString *)sfpPluginDisplayName {
    return @"Quick Town Utilities";
}

- (NSString *)sfpPluginVersion {
    return @SFP_TWEAK_VERSION;
}

- (NSString *)sfpPluginMinRole {
    return @"player";
}

- (NSString *)sfpPluginDescription {
    return @"1-tap World Weather Sync & Account Role HUD inside Mods & Perf.";
}

- (CGFloat)buildAddonUIInContainer:(UIView *)card
                            startY:(CGFloat)startY
                             width:(CGFloat)w
                        controller:(UIViewController *)controller {
    (void)controller;
    CGFloat pad = 16.0f;
    CGFloat innerW = w - pad * 2.0f;
    CGFloat y = startY + 4.0f;

    [card addSubview:SFPMaterialMakeEyebrow(@"QUICK TOWN PLUGIN · DYNAMIC DYLIB",
                                            CGRectMake(pad + 2.0f, y, innerW - 4.0f, 15.0f),
                                            SFP_M3_ON_SURFACE_VAR_HEX)];
    y += 19.0f;

    UIView *box = SFPMaterialMakeCard(CGRectMake(pad, y, innerW, 96.0f), SFP_M3_CONTAINER_HEX, SFP_M3_RADIUS_CARD, 0.08f);
    [_infoLabel release];
    _infoLabel = [[UILabel alloc] initWithFrame:CGRectMake(14.0f, 10.0f, innerW - 28.0f, 34.0f)];
    _infoLabel.backgroundColor = [UIColor clearColor];
    _infoLabel.textColor = SFPColorFromHex(SFP_M3_ON_SURFACE_HEX, 1.0f);
    _infoLabel.font = [UIFont systemFontOfSize:11.5f];
    _infoLabel.numberOfLines = 2;
    _infoLabel.adjustsFontSizeToFitWidth = YES;
    [box addSubview:_infoLabel];

    UIButton *syncBtn = SFPMaterialMakeButton(@"Ping Server & Sync World",
                                              CGRectMake(14.0f, 50.0f, innerW - 28.0f, 36.0f),
                                              SFPMaterialRoleTealTonal,
                                              18.0f,
                                              self,
                                              @selector(onPingAndSync),
                                              0);
    [box addSubview:syncBtn];
    [card addSubview:box];
    [self refreshAddonUI];
    return y + 106.0f;
}

- (void)refreshAddonUI {
    if (!_infoLabel) return;
    SFPAddonHost *h = _host ?: SFPQTGetHost();
    NSString *role = h ? [[h userRole] uppercaseString] : @"PLAYER";
    NSString *srv = h ? ([h serverURL] ?: @"-") : @"-";
    _infoLabel.text = [NSString stringWithFormat:@"Role: %@ · Server: %@", role, srv];
}

- (void)onPingAndSync {
    SFPAddonHost *h = _host ?: SFPQTGetHost();
    if (!h) return;
    [h recordBreadcrumbCategory:@"plugin" detail:@"quicktown_sync"];
    [h requestWorldSyncNow];
    [h showToastOrAlertTitle:@"Quick Town" message:@"World sync requested cleanly."];
}

@end

__attribute__((constructor))
static void SFPQuickTownPluginInitialize(void) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    SFPQuickTownPlugin *inst = [SFPQuickTownPlugin shared];
    [[NSNotificationCenter defaultCenter] addObserver:inst
                                             selector:@selector(onCoreDidInit:)
                                                 name:kSFPPrivateCoreDidInitNotification
                                               object:nil];
    [inst attachIfReady:nil];
    [pool drain];
}
