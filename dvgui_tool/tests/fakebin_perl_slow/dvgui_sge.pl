#!/usr/bin/perl
# fake Perl/Tk dvgui (test only): Load asks getOpenFile and writes loaded.txt
use strict;
use Tk;
use Cwd;
my $mw = MainWindow->new;
$mw->title("Focaltech' physical design verification GUI v1.0");
$mw->Label(-text => "Run-time setting", -width => 60, -height => 8)->pack;
my $f = $mw->Frame->pack(-fill => 'x');
$f->Button(-text => "Save")->pack(-side => 'left', -padx => 40);
$f->Button(-text => "Load", -command => sub {
    my $fn = $mw->getOpenFile(-initialdir => getcwd());
    open(my $o, '>', 'loaded.txt'); print $o (defined $fn ? $fn : ''); close $o;
})->pack(-side => 'left', -padx => 40);
$f->Button(-text => "Run", -command => sub {
    my $n = 0;
    if (open(my $i, '<', 'ran.txt')) { $n = <$i>; close $i; }
    open(my $o, '>', 'ran.txt'); print $o ($n + 1); close $o;
})->pack(-side => 'left', -padx => 40);
$f->Button(-text => "Stop", -state => 'disabled')->pack(-side => 'left', -padx => 40);
$mw->update; select(undef,undef,undef,5);
$mw->after(20000, sub { exit 0 });
MainLoop;
